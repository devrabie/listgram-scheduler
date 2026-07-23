import mysql.connector
from mysql.connector import pooling
from datetime import datetime
import logging
from config import DB_CONFIG

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

class Database:
    def __init__(self):
        self.pool = None
        self.config = DB_CONFIG
        self.initialize_pool()

    def initialize_pool(self):
        try:
            self.pool = pooling.MySQLConnectionPool(
                pool_name="mypool",
                pool_size=5,
                **self.config
            )
            logging.info("Database connection pool initialized successfully.")
        except mysql.connector.Error as e:
            logging.error(f"Error initializing connection pool: {str(e)}")
            raise

    def get_connection(self):
        try:
            return self.pool.get_connection()
        except mysql.connector.Error as e:
            logging.error(f"Error getting connection from pool: {str(e)}")
            raise

    def fetch_tasks(self, command_type):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor(dictionary=True)
            if command_type == 'publish':
                query = "SELECT * FROM ext_tim WHERE command LIKE 'نشر%' OR command = 'انشر' OR command = 'مسح رد' ORDER BY Count ASC LIMIT 30"
            elif command_type == 'spy':
                query = "SELECT * FROM ext_tim WHERE command = 'spy' ORDER BY Count ASC LIMIT 7"
            elif command_type == 'lift':
                query = "SELECT * FROM ext_tim WHERE command = 'lift' ORDER BY Count ASC LIMIT 7"
            elif command_type == 'build':
                query = "SELECT * FROM `ext_tim` WHERE command LIKE '%انشاء%' OR command LIKE '%جهتين%' OR command LIKE '%تنازلي%' OR command LIKE '%تصاعدي%' OR command LIKE '%متوسط%' OR command LIKE '%قنوات%' OR command LIKE '%تحديث%' OR command LIKE '%تقرير.الزيادة%' OR command LIKE '%تقرير.الزيادة%' OR command LIKE '%عشوائي%' OR command LIKE '%ايقاف%' ORDER BY `Count` DESC LIMIT 10"
            elif command_type == 'Check':
                query = "SELECT * FROM ext_tim WHERE command LIKE 'فحص%' ORDER BY updated_at ASC LIMIT 10"
            elif command_type == 'Delist':
                query = "SELECT * FROM ext_tim WHERE command = 'احذف' OR command = 'احذف ' OR command = ' احذف' OR command = 'حذف' ORDER BY Count ASC LIMIT 15"
            elif command_type == 'Opn':
                query = "SELECT * FROM ext_tim WHERE command = 'توقف' OR command LIKE '%ابدا%' OR command LIKE '%توقف%' OR command LIKE '%ايقاف%' ORDER BY updated_at ASC LIMIT 15"
            elif command_type == 'Report':
                query = "SELECT * FROM ext_tim WHERE command = 'Report' ORDER BY updated_at ASC LIMIT 30"
            elif command_type == 'Seditor':
                query = "SELECT * FROM ext_tim WHERE command LIKE '%تعديل%' OR command = 'Members' ORDER BY updated_at ASC LIMIT 10"
            # sndpost
            elif command_type == 'Sre':
               query = "SELECT * FROM ext_tim WHERE command LIKE '%Sre%' ORDER BY updated_at ASC LIMIT 10"
            elif command_type == 'Sndpost':
               query = "SELECT * FROM ext_tim WHERE command LIKE 'ارسال%' OR command LIKE '%ارسال%' ORDER BY updated_at ASC LIMIT 10"
            elif command_type == 'DelPost':
                query = "SELECT * FROM ext_tim WHERE command LIKE '%احذف%' and command <> 'احذف كل المنشورات' and command <> 'احذف' and command <> 'احذف ' ORDER BY `ext_tim`.`updated_at`ASC LIMIT 10"
            elif command_type == 'DeleteAll':
                query = "SELECT * FROM `ext_tim`  WHERE  command = 'احذف كل المنشورات' OR command = 'حذف.الكل' OR command = 'حذف.الكل '  ORDER BY `updated_at` ASC LIMIT 10"
            elif command_type == 'ResendList':
                query = "SELECT * FROM `ext_tim`  WHERE command = 'رفع' or command = 'رفع ' ORDER BY `Count` ASC LIMIT 7"
            elif command_type == 'Resend':
                query = "SELECT * FROM `ext_tim`  WHERE (command  LIKE  '%ارفع%' OR command LIKE '%رفع%') AND command NOT IN ('رفع', 'رفع ', ' رفع') ORDER BY `updated_at` ASC LIMIT 10"
            else:
                query = f"SELECT * FROM ext_tim WHERE command = '{command_type}' ORDER BY Count ASC LIMIT 30"
            cursor.execute(query)
            tasks = cursor.fetchall()
            cursor.close()
            logging.info(f"Fetched {len(tasks)} tasks for {command_type}")
            return tasks
        except mysql.connector.Error as e:
            logging.error(f"Error fetching tasks for {command_type}: {str(e)}")
            return []
        finally:
            if connection and connection.is_connected():
                connection.close()

    def delete_task(self, task_id):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            cursor.execute("DELETE FROM ext_tim WHERE id = %s", (task_id,))
            connection.commit()
            cursor.close()
            logging.info(f"Task {task_id} deleted successfully.")
        except mysql.connector.Error as e:
            logging.error(f"Error deleting task {task_id}: {str(e)}")
        finally:
            if connection and connection.is_connected():
                connection.close()

    def log_execution(self, command, idbot, status, duration, error_message=None):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            query = """
                    INSERT INTO execution_logs (command, idbot, status, execution_time, duration, error_message)
                    VALUES (%s, %s, %s, %s, %s, %s) \
                    """
            cursor.execute(query, (command, idbot, status, datetime.now(), duration, error_message))
            connection.commit()
            cursor.close()
            logging.info(f"Logged execution: {command}, {idbot}, {status}")
        except mysql.connector.Error as e:
            logging.error(f"Error logging execution: {str(e)}")
        finally:
            if connection and connection.is_connected():
                connection.close()

    def update_bot_stats(self, command, idbot, status, duration):
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            # تحديث الإحصائيات أو إنشاء سجل جديد
            query = """
                    INSERT INTO bot_stats (idbot, command, success_count, failure_count, total_duration, last_execution)
                    VALUES (%s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                                             success_count = success_count + %s,
                                             failure_count = failure_count + %s,
                                             total_duration = total_duration + %s,
                                             last_execution = %s \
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
            if connection and connection.is_connected():
                connection.close()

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
            if connection and connection.is_connected():
                connection.close()