import time
import mysql.connector
from mysql.connector import pooling
from datetime import datetime
import logging
from config import DB_CONFIG, DB_POOL_SIZE, FACTORY_QUEUE_TABLES

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

# Allowed queue tables — never interpolate untrusted names into SQL.
ALLOWED_TASK_TABLES = frozenset({'ext_tim', *FACTORY_QUEUE_TABLES})


class Database:
    def __init__(self):
        self.pool = None
        self.config = DB_CONFIG
        self.initialize_pool()

    def initialize_pool(self):
        try:
            self.pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=DB_POOL_SIZE,
                pool_reset_session=True,
                **self.config
            )
            logging.info("Database connection pool initialized successfully (size=%s).", DB_POOL_SIZE)
        except mysql.connector.Error as e:
            logging.error(f"Error initializing connection pool: {str(e)}")
            raise

    def get_connection(self):
        last_error = None
        for attempt in range(1, 4):
            try:
                connection = self.pool.get_connection()
                try:
                    connection.ping(reconnect=True, attempts=2, delay=0)
                except mysql.connector.Error:
                    try:
                        connection.close()
                    except Exception:
                        pass
                    raise
                return connection
            except mysql.connector.Error as e:
                last_error = e
                logging.error(
                    f"Error getting connection from pool (attempt {attempt}/3): {e}"
                )
                time.sleep(0.2 * attempt)
        raise last_error

    def _release_connection(self, connection):
        """Always return a pooled connection, even if it dropped."""
        if connection is None:
            return
        try:
            connection.close()
        except Exception:
            logging.debug("Error returning connection to pool", exc_info=True)

    def close(self):
        """No-op placeholder for shutdown compatibility (pooled connections)."""
        logging.info("Database pool shutdown requested (connections returned to pool).")

    def _ext_tim_query(self, command_type: str):
        """Return (sql, params) for ext_tim fetches. Parameterized — no f-string values."""
        if command_type == 'publish':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s OR command = %s OR command = %s "
                "ORDER BY Count ASC LIMIT 30",
                ('نشر%', 'انشر', 'مسح رد'),
            )
        if command_type == 'spy':
            return (
                "SELECT * FROM ext_tim WHERE command = %s ORDER BY Count ASC LIMIT 7",
                ('spy',),
            )
        if command_type == 'lift':
            return (
                "SELECT * FROM ext_tim WHERE command = %s ORDER BY Count ASC LIMIT 7",
                ('lift',),
            )
        if command_type == 'build':
            return (
                "SELECT * FROM `ext_tim` WHERE command LIKE %s OR command LIKE %s OR command LIKE %s "
                "OR command LIKE %s OR command LIKE %s OR command LIKE %s OR command LIKE %s "
                "OR command LIKE %s OR command LIKE %s OR command LIKE %s "
                "ORDER BY `Count` DESC LIMIT 10",
                (
                    '%انشاء%', '%جهتين%', '%تنازلي%', '%تصاعدي%', '%متوسط%',
                    '%قنوات%', '%تحديث%', '%تقرير.الزيادة%', '%عشوائي%', '%ايقاف%',
                ),
            )
        if command_type == 'Check':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s ORDER BY updated_at ASC LIMIT 10",
                ('فحص%',),
            )
        if command_type == 'Delist':
            # Include "احذف 74" one-shot post deletes; exclude bulk-delete commands.
            return (
                "SELECT * FROM ext_tim WHERE ("
                "command IN (%s, %s, %s, %s) OR command LIKE %s OR command LIKE %s"
                ") AND command NOT IN (%s, %s, %s) ORDER BY Count ASC LIMIT 15",
                (
                    'احذف', 'احذف ', ' احذف', 'حذف', 'احذف %', 'حذف %',
                    'احذف كل المنشورات', 'حذف.الكل', 'حذف.الكل ',
                ),
            )
        if command_type == 'Opn':
            return (
                "SELECT * FROM ext_tim WHERE command = %s OR command LIKE %s OR command LIKE %s "
                "OR command LIKE %s ORDER BY updated_at ASC LIMIT 15",
                ('توقف', '%ابدا%', '%توقف%', '%ايقاف%'),
            )
        if command_type == 'Report':
            return (
                "SELECT * FROM ext_tim WHERE command = %s ORDER BY updated_at ASC LIMIT 30",
                ('Report',),
            )
        if command_type == 'Seditor':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s OR command = %s "
                "ORDER BY updated_at ASC LIMIT 10",
                ('%تعديل%', 'Members'),
            )
        if command_type == 'Sre':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s ORDER BY updated_at ASC LIMIT 10",
                ('%Sre%',),
            )
        if command_type == 'Sndpost':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s ORDER BY updated_at ASC LIMIT 10",
                ('%ارسال%',),
            )
        if command_type == 'DelPost':
            return (
                "SELECT * FROM ext_tim WHERE command LIKE %s AND command <> %s AND command <> %s "
                "AND command <> %s AND command NOT LIKE %s AND command NOT LIKE %s "
                "ORDER BY `updated_at` ASC LIMIT 10",
                ('%احذف%', 'احذف كل المنشورات', 'احذف', 'احذف ', 'احذف %', 'حذف %'),
            )
        if command_type == 'DeleteAll':
            return (
                "SELECT * FROM `ext_tim` WHERE command IN (%s, %s, %s) ORDER BY `updated_at` ASC LIMIT 10",
                ('احذف كل المنشورات', 'حذف.الكل', 'حذف.الكل '),
            )
        if command_type == 'ResendList':
            return (
                "SELECT * FROM `ext_tim` WHERE command IN (%s, %s) ORDER BY `Count` ASC LIMIT 7",
                ('رفع', 'رفع '),
            )
        if command_type == 'Resend':
            return (
                "SELECT * FROM `ext_tim` WHERE (command LIKE %s OR command LIKE %s) "
                "AND command NOT IN (%s, %s, %s) ORDER BY `updated_at` ASC LIMIT 10",
                ('%ارفع%', '%رفع%', 'رفع', 'رفع ', ' رفع'),
            )
        # Factory-style command names that may land in ext_tim
        if command_type in ('Slist', 'Slistup', 'Spost1', 'Sandlist', 'Sandlistup', 'Lift', 'Deletelist'):
            return (
                "SELECT * FROM ext_tim WHERE command = %s ORDER BY updated_at ASC LIMIT 15",
                (command_type,),
            )
        return (
            "SELECT * FROM ext_tim WHERE command = %s ORDER BY Count ASC LIMIT 30",
            (command_type,),
        )

    def fetch_tasks(self, command_type, table='ext_tim'):
        if table not in ALLOWED_TASK_TABLES:
            logging.error(f"Refusing fetch from disallowed table: {table}")
            return []

        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor(dictionary=True)

            if table == 'ext_tim':
                query, params = self._ext_tim_query(command_type)
            elif command_type == 'factory_all':
                # Drain mixed factory queue rows (legacy BotFactory fan-out)
                query = (
                    f"SELECT * FROM `{table}` ORDER BY `updated_at` ASC LIMIT 15"
                )
                params = ()
            elif command_type == 'factory_misc':
                query = (
                    f"SELECT * FROM `{table}` WHERE command NOT IN (%s, %s, %s) "
                    f"ORDER BY `updated_at` ASC LIMIT 10"
                )
                params = ('Slist', 'Slistup', 'Spost1')
            else:
                query = (
                    f"SELECT * FROM `{table}` WHERE command = %s "
                    f"ORDER BY `updated_at` ASC LIMIT 10"
                )
                params = (command_type,)

            cursor.execute(query, params)
            tasks = cursor.fetchall()
            cursor.close()
            logging.info(f"Fetched {len(tasks)} tasks for {command_type} from {table}")
            return tasks
        except mysql.connector.Error as e:
            logging.error(f"Error fetching tasks for {command_type} from {table}: {str(e)}")
            return []
        finally:
            self._release_connection(connection)

    def delete_task(self, task_id, table='ext_tim'):
        if table not in ALLOWED_TASK_TABLES:
            logging.error(f"Refusing delete from disallowed table: {table}")
            return False

        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            cursor.execute(f"DELETE FROM `{table}` WHERE id = %s", (task_id,))
            connection.commit()
            cursor.close()
            logging.info(f"Task {task_id} deleted successfully from {table}.")
            return True
        except mysql.connector.Error as e:
            logging.error(f"Error deleting task {task_id} from {table}: {str(e)}")
            return False
        finally:
            self._release_connection(connection)

    def finalize_task(self, task_id, table, command, idbot, status, duration, error_message=None):
        """
        Delete the queue row and write logs/stats on a single connection.
        Prevents a success burst from taking 3 pool slots per worker.
        Returns True if the queue row was deleted (or was already gone).
        """
        if table not in ALLOWED_TASK_TABLES:
            logging.error(f"Refusing finalize on disallowed table: {table}")
            return False

        deleted = False
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            cursor.execute(f"DELETE FROM `{table}` WHERE id = %s", (task_id,))
            connection.commit()
            deleted = True
            now = datetime.now()
            try:
                cursor.execute(
                    """
                    INSERT INTO execution_logs (command, idbot, status, execution_time, duration, error_message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (command, idbot, status, now, duration, error_message),
                )
                success = 1 if status == 'success' else 0
                failure = 1 if status == 'failed' else 0
                cursor.execute(
                    """
                    INSERT INTO bot_stats (idbot, command, success_count, failure_count, total_duration, last_execution)
                    VALUES (%s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                                             success_count = success_count + %s,
                                             failure_count = failure_count + %s,
                                             total_duration = total_duration + %s,
                                             last_execution = %s
                    """,
                    (
                        idbot, command, success, failure, duration, now,
                        success, failure, duration, now,
                    ),
                )
                connection.commit()
            except mysql.connector.Error as log_err:
                logging.error(f"Queue row {task_id} deleted but log/stats failed: {log_err}")
            cursor.close()
            logging.info(f"Logged execution: {command}, {idbot}, {status}")
            return True
        except mysql.connector.Error as e:
            logging.error(f"Error finalizing task {task_id} from {table}: {e}")
            if not deleted:
                return self.delete_task(task_id, table=table)
            return True
        finally:
            self._release_connection(connection)

    def log_execution(self, command, idbot, status, duration, error_message=None):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            query = """
                    INSERT INTO execution_logs (command, idbot, status, execution_time, duration, error_message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """
            cursor.execute(query, (command, idbot, status, datetime.now(), duration, error_message))
            connection.commit()
            cursor.close()
            logging.info(f"Logged execution: {command}, {idbot}, {status}")
        except mysql.connector.Error as e:
            logging.error(f"Error logging execution: {str(e)}")
        finally:
            self._release_connection(connection)

    def update_bot_stats(self, command, idbot, status, duration):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            query = """
                    INSERT INTO bot_stats (idbot, command, success_count, failure_count, total_duration, last_execution)
                    VALUES (%s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                                             success_count = success_count + %s,
                                             failure_count = failure_count + %s,
                                             total_duration = total_duration + %s,
                                             last_execution = %s
                    """
            success = 1 if status == 'success' else 0
            failure = 1 if status == 'failed' else 0
            cursor.execute(query, (
                idbot, command, success, failure, duration, datetime.now(),
                success, failure, duration, datetime.now()
            ))
            connection.commit()
            cursor.close()
            logging.info(f"Updated bot stats: {command}, {idbot}, {status}")
        except mysql.connector.Error as e:
            logging.error(f"Error updating bot stats: {str(e)}")
        finally:
            self._release_connection(connection)

    def clean_old_logs(self, days=7):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            query = "DELETE FROM execution_logs WHERE created_at < NOW() - INTERVAL %s DAY"
            cursor.execute(query, (days,))
            deleted_rows = cursor.rowcount
            connection.commit()
            cursor.close()
            logging.info(f"Cleaned {deleted_rows} old logs older than {days} days.")
        except mysql.connector.Error as e:
            logging.error(f"Error cleaning old logs: {str(e)}")
        finally:
            self._release_connection(connection)
