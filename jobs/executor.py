from concurrent.futures import ThreadPoolExecutor
from tenacity import retry, stop_after_attempt, wait_fixed
import requests
import time
import logging
import threading  # <== أضفنا هذا

from utils.database import Database
from utils.telegram import Telegram

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.StreamHandler()]
)

class Executor:
    def __init__(self):
        try:
            self.db = Database()
            self.telegram = Telegram()
            self.max_concurrent_tasks = 5
            self.semaphore = threading.Semaphore(self.max_concurrent_tasks)  # <== هنا
            self.executor = ThreadPoolExecutor(max_workers=self.max_concurrent_tasks)
            self.command_urls = {
                'publish': 'https://snd.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
                'spy': 'https://spy.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
                'lift': 'https://lift.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
                'sndpost': 'https://sndpost.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
                'default': 'https://cron.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}'
            }
            self.last_cleanup = time.time()
            logging.info("Executor initialized with database and Telegram.")
        except Exception as e:
            logging.error(f"Failed to initialize Executor: {str(e)}")
            raise

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
    def execute_command(self, task, command_type):
        with self.semaphore:  # <== أهم تعديل هنا
            start_time = time.time()
            id, idbot, command = task['id'], task['idbot'], task['command']
            try:
                url_template = self.command_urls.get(command_type, self.command_urls['default'])
                url = url_template.format(idbot=idbot, command=command, id=id)
                logging.info(f"Starting execution of command: {command} for bot {idbot} at {url}")
                response = requests.post(url, timeout=10)
                if response.status_code == 200:
                    self.db.delete_task(id)
                    duration = time.time() - start_time
                    self.db.log_execution(command, idbot, 'success', duration)
                    self.db.update_bot_stats(command, idbot, 'success', duration)
                    logging.info(f"Command {command} for bot {idbot} executed successfully. Duration: {duration:.2f}s")
                else:
                    raise Exception(f"HTTP error {response.status_code}")
            except Exception as e:
                duration = time.time() - start_time
                error_message = str(e)
                self.db.log_execution(command, idbot, 'failed', duration, error_message)
                self.db.update_bot_stats(command, idbot, 'failed', duration)
                logging.error(f"Error executing {command} for bot {idbot}: {error_message}. Duration: {duration:.2f}s")
                self.telegram.send_message(f"Critical error: {command} for {idbot} failed: {error_message}")
                raise

    def process_queue(self):
        command_types = ['spy', 'lift', 'build', 'Check', 'Delist', 'Opn', 'Report', 'Seditor','Sndpost', 'DelPost', 'Resend', 'publish', 'Sre', 'DeleteAll', 'ResendList']
        futures = []
        for command_type in command_types:
            try:
                tasks = self.db.fetch_tasks(command_type)
                if tasks:
                    logging.info(f"Processing {len(tasks)} tasks for {command_type}")
                    for task in tasks:
                        logging.debug(f"Submitting task: {task['command']} for bot {task['idbot']}")
                        future = self.executor.submit(self.execute_command, task, command_type)
                        futures.append(future)
                    for future in futures:
                        try:
                            future.result()
                        except Exception as e:
                            task = tasks[futures.index(future)]
                            self.db.delete_task(task['id'])
                            logging.info(f"Deleted failed task {task['id']} for bot {task['idbot']} after retries")
                            self.telegram.send_message(
                                f"Deleted task {task['id']} for bot {task['idbot']} after repeated failures: {str(e)}"
                            )
                    futures.clear()
                    logging.info(f"Completed processing tasks for {command_type}")
                else:
                    logging.info(f"No tasks found for {command_type}")
            except Exception as e:
                logging.error(f"Error processing tasks for {command_type}: {str(e)}")

    def start(self):
        logging.info("Starting queue processing...")
        while True:
            try:
                self.process_queue()
                current_time = time.time()
                if current_time - self.last_cleanup >= 24 * 3600:
                    self.db.clean_old_logs(days=7)
                    self.last_cleanup = current_time
                logging.debug("Queue processed, waiting 10 seconds...")
                time.sleep(10)
            except Exception as e:
                logging.error(f"Error in queue processing loop: {str(e)}")
                time.sleep(10)
