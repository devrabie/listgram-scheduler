from concurrent.futures import ThreadPoolExecutor, as_completed
from tenacity import retry, stop_after_attempt, wait_fixed
import requests
import time
import logging
import threading
from urllib.parse import urlencode, urlparse, parse_qs, urlunparse

from utils.database import Database
from utils.telegram import Telegram
from config import (
    CRON_SECRET,
    CRON_URL_TEMPLATES,
    HTTP_TIMEOUT,
    HTTP_CONNECT_TIMEOUT,
    MAX_CONCURRENT_TASKS,
    FACTORY_QUEUE_TABLES,
    BOT_COOLDOWN_SECONDS,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.StreamHandler()]
)


def resolve_command_type(command: str) -> str:
    """Map a raw queue command string to a cron URL template key."""
    cmd = (command or '').strip()
    if cmd in ('Slist', 'Sandlist', 'انشر') or cmd.startswith('نشر'):
        return 'publish'
    if cmd in ('spy',):
        return 'spy'
    if cmd in ('lift', 'Lift', 'رفع', 'رفع '):
        return 'lift'
    if cmd in ('Spost1',) or 'ارسال' in cmd:
        return 'sndpost'
    return 'default'


class Executor:
    def __init__(self):
        try:
            self.db = Database()
            self.telegram = Telegram()
            self.max_concurrent_tasks = MAX_CONCURRENT_TASKS
            self.semaphore = threading.Semaphore(self.max_concurrent_tasks)
            self.executor = ThreadPoolExecutor(max_workers=self.max_concurrent_tasks)
            self.command_urls = CRON_URL_TEMPLATES
            self.last_cleanup = time.time()
            self.bot_cooldown = BOT_COOLDOWN_SECONDS
            self._bot_lock = threading.Lock()
            self._active_bots = set()
            self._bot_last_completed = {}
            logging.info(
                f"Executor initialized with database, Telegram, and bot cooldown: {self.bot_cooldown}s."
            )
        except Exception as e:
            logging.error(f"Failed to initialize Executor: {str(e)}")
            raise

    def _build_url(self, url_template: str, idbot, command, task_id) -> str:
        url = url_template.format(idbot=idbot, command=command, id=task_id)
        if CRON_SECRET:
            parts = urlparse(url)
            query = parse_qs(parts.query, keep_blank_values=True)
            query['cron_secret'] = [CRON_SECRET]
            # Flatten for urlencode
            flat = []
            for key, values in query.items():
                for value in values:
                    flat.append((key, value))
            url = urlunparse(parts._replace(query=urlencode(flat)))
        return url

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
    def execute_command(self, task, command_type, table='ext_tim'):
        with self.semaphore:
            start_time = time.time()
            task_id, idbot, command = task['id'], task['idbot'], task['command']
            try:
                url_key = command_type if command_type in self.command_urls else resolve_command_type(command)
                if url_key not in self.command_urls:
                    url_key = 'default'
                url_template = self.command_urls.get(url_key, self.command_urls['default'])
                url = self._build_url(url_template, idbot, command, task_id)
                logging.info(f"Starting execution of command: {command} for bot {idbot} at {url.split('cron_secret=')[0]}…")
                response = requests.post(
                    url,
                    timeout=(HTTP_CONNECT_TIMEOUT, HTTP_TIMEOUT),
                )
                if response.status_code == 200:
                    duration = time.time() - start_time
                    self.db.finalize_task(task_id, table, command, idbot, 'success', duration)
                    logging.info(
                        f"Command {command} for bot {idbot} executed successfully. Duration: {duration:.2f}s"
                    )
                else:
                    raise Exception(f"HTTP error {response.status_code}")
            except Exception as e:
                duration = time.time() - start_time
                error_message = str(e)
                self.db.log_execution(command, idbot, 'failed', duration, error_message)
                self.db.update_bot_stats(command, idbot, 'failed', duration)
                logging.error(
                    f"Error executing {command} for bot {idbot}: {error_message}. Duration: {duration:.2f}s"
                )
                self.telegram.send_message(
                    f"Critical error: {command} for {idbot} failed: {error_message}"
                )
                raise

    def _claim_task_for_bot(self, task) -> bool:
        """
        Atomically check and claim execution for a task's bot.
        Returns True if the task can be dispatched immediately.
        Returns False if the bot is busy, in cooldown, or scheduled in future.
        """
        idbot = task.get('idbot')
        if not idbot:
            return True

        now = time.time()
        # 1. Check if task has a future scheduled execution time
        updated_at = task.get('updated_at')
        if updated_at and updated_at > now:
            logging.debug(
                f"Task {task.get('id')} for bot {idbot} scheduled for future "
                f"({updated_at} > {now:.0f}). Skipping."
            )
            return False

        with self._bot_lock:
            # 2. Check if bot is currently running a task
            if idbot in self._active_bots:
                logging.info(
                    f"Bot {idbot} is currently executing another task. "
                    f"Task {task.get('id')} ({task.get('command')}) deferred."
                )
                return False

            # 3. Check cooldown since last task completed
            last_time = self._bot_last_completed.get(idbot, 0)
            elapsed = now - last_time
            if elapsed < self.bot_cooldown:
                logging.info(
                    f"Bot {idbot} in cooldown ({elapsed:.1f}s / {self.bot_cooldown}s). "
                    f"Task {task.get('id')} ({task.get('command')}) deferred."
                )
                return False

            # Bot is free! Claim it.
            self._active_bots.add(idbot)
            return True

    def _release_bot(self, idbot):
        """Release the bot lock and record completion timestamp for cooldown."""
        if not idbot:
            return
        with self._bot_lock:
            self._active_bots.discard(idbot)
            self._bot_last_completed[idbot] = time.time()

    def _run_task_wrapper(self, task, command_type, table):
        """Wrapper ensuring the bot lock is released and cooldown recorded even on errors."""
        idbot = task.get('idbot')
        try:
            return self.execute_command(task, command_type, table)
        finally:
            self._release_bot(idbot)

    def _clean_old_bot_cooldowns(self):
        """Prune tracking timestamps older than 1 hour to prevent memory growth."""
        cutoff = time.time() - 3600
        with self._bot_lock:
            self._bot_last_completed = {
                b: ts for b, ts in self._bot_last_completed.items() if ts > cutoff
            }

    def _submit_batch(self, tasks, command_type, table='ext_tim'):
        if not tasks:
            return

        claimable_tasks = []
        for task in tasks:
            if self._claim_task_for_bot(task):
                claimable_tasks.append(task)

        if not claimable_tasks:
            return

        logging.info(f"Processing {len(claimable_tasks)} tasks for {command_type} from {table}")
        future_map = {
            self.executor.submit(self._run_task_wrapper, task, command_type, table): task
            for task in claimable_tasks
        }
        for future in as_completed(future_map):
            task = future_map[future]
            try:
                future.result()
            except Exception as e:
                # After tenacity retries exhausted — drop task to avoid permanent stuck queue
                deleted = False
                for attempt in range(1, 4):
                    if self.db.delete_task(task['id'], table=table):
                        deleted = True
                        break
                    time.sleep(0.3 * attempt)
                if deleted:
                    logging.info(
                        f"Deleted failed task {task['id']} for bot {task['idbot']} "
                        f"from {table} after retries: {e}"
                    )
                else:
                    logging.error(
                        f"Could not delete failed task {task['id']} from {table} after pool retries"
                    )
                self.telegram.send_message(
                    f"Deleted task {task['id']} for bot {task['idbot']} "
                    f"from {table} after repeated failures: {e}"
                )
        logging.info(f"Completed processing tasks for {command_type} from {table}")

    def process_ext_tim_queue(self):
        command_types = [
            'spy', 'lift', 'build', 'Check', 'Delist', 'Opn', 'Report', 'Seditor',
            'Sndpost', 'DelPost', 'Resend', 'publish', 'Sre', 'DeleteAll', 'ResendList',
            # Factory / list-bot command names that may be queued in ext_tim
            'Slist', 'Slistup', 'Spost1', 'Sandlist', 'Sandlistup', 'Lift', 'Deletelist',
        ]
        for command_type in command_types:
            try:
                tasks = self.db.fetch_tasks(command_type, table='ext_tim')
                self._submit_batch(tasks, command_type, table='ext_tim')
            except Exception as e:
                logging.error(f"Error processing ext_tim tasks for {command_type}: {str(e)}")

    def process_factory_queues(self):
        """
        Drain BotFactory tables previously handled by PHP Upext*/Uextpro* heduled().
        Writers (e.g. SndClaas::dbext_up) still insert into ext_up / ext_up_pro.
        """
        factory_slices = [
            ('Slist', 'publish'),
            ('Slistup', 'default'),
            ('Spost1', 'sndpost'),
            ('factory_misc', 'default'),
        ]
        for table in FACTORY_QUEUE_TABLES:
            for fetch_key, url_key in factory_slices:
                try:
                    tasks = self.db.fetch_tasks(fetch_key, table=table)
                    self._submit_batch(tasks, url_key, table=table)
                except Exception as e:
                    logging.error(
                        f"Error processing factory queue {table}/{fetch_key}: {str(e)}"
                    )

    def process_queue(self):
        self.process_ext_tim_queue()
        self.process_factory_queues()

    def start(self):
        logging.info("Starting queue processing (ext_tim + factory ext_up/ext_up_pro)...")
        while True:
            try:
                self.process_queue()
                current_time = time.time()
                if current_time - self.last_cleanup >= 24 * 3600:
                    self.db.clean_old_logs(days=7)
                    self._clean_old_bot_cooldowns()
                    self.last_cleanup = current_time
                logging.debug("Queue processed, waiting 10 seconds...")
                time.sleep(10)
            except Exception as e:
                logging.error(f"Error in queue processing loop: {str(e)}")
                time.sleep(10)
