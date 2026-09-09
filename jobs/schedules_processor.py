import logging
import mysql.connector
import time
import sys
import os
import datetime
import pytz
from dotenv import load_dotenv

try:
    from config import ONE_TIME_BATCH_LIMIT
except ImportError:
    ONE_TIME_BATCH_LIMIT = 80

# -------------------------------------------------
# 1. الإعدادات والمعلومات الأساسية
# -------------------------------------------------

load_dotenv()

_db_user = os.getenv('DB_USER', '')
_db_password = os.getenv('DB_PASSWORD', '')
_db_name = os.getenv('DB_NAME', os.getenv('DB_DATABASE', ''))
if not _db_user or not _db_password or not _db_name:
    raise RuntimeError('DB_USER, DB_PASSWORD, and DB_NAME must be set')

DB_CONFIG = {
    'host': os.getenv('DB_HOST', '127.0.0.1'),
    'user': _db_user,
    'password': _db_password,
    'database': _db_name,
    'connection_timeout': int(os.getenv('DB_CONNECT_TIMEOUT', '10')),
}

# قائمة المناطق الزمنية وأسماؤها المختصرة والكاملة
SUPPORTED_TIMEZONES = {
    'Asia/Aden': 'Aden',
    'Asia/Baghdad': 'Baghdad',
    'Asia/Riyadh': 'Riyadh',
    'Asia/Gaza': 'Gaza',
    'Asia/Damascus': 'Damascus',
    'Asia/Amman': 'Amman',
    'Asia/Qatar': 'Qatar',
    'Africa/Khartoum': 'Khartoum',
    'Africa/Cairo': 'Cairo'
}

VALID_DAYS = ['Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

# ذاكرة مؤقتة لمنع تكرار إدراج التواقيت المكررة خلال نفس الدقيقة
_processed_cache = {}
_CACHE_TTL_SECONDS = 600  # الاحتفاظ لمدة 10 دقائق


def _clean_expired_cache():
    now = time.time()
    expired_keys = [k for k, ts in _processed_cache.items() if now - ts > _CACHE_TTL_SECONDS]
    for k in expired_keys:
        del _processed_cache[k]


def clean_command(command: str) -> str:
    if not command:
        return ''
    cleaned = command.replace('>', '').replace('<', '')
    return cleaned.replace('حزف', 'حذف').strip()


def get_time_variations(dt: datetime.datetime) -> list:
    """توليد جميع صيغ الوقت المحتملة لمطابقة حقل times في قاعدة البيانات."""
    h_24 = dt.hour
    h_12 = dt.hour % 12 or 12
    minute = dt.minute
    am_pm = 'pm' if h_24 >= 12 else 'am'
    AM_PM = am_pm.upper()

    variations = {
        f"{h_12:02d}:{minute:02d}{am_pm}",    # '08:00pm'
        f"{h_12}:{minute:02d}{am_pm}",        # '8:00pm'
        f"{h_12:02d}:{minute:02d} {am_pm}",   # '08:00 pm'
        f"{h_12}:{minute:02d} {am_pm}",       # '8:00 pm'
        f"{h_12:02d}:{minute:02d}{AM_PM}",    # '08:00PM'
        f"{h_12}:{minute:02d}{AM_PM}",        # '8:00PM'
        f"{h_12:02d}:{minute:02d} {AM_PM}",   # '08:00 PM'
        f"{h_12}:{minute:02d} {AM_PM}",       # '8:00 PM'
    }
    return list(variations)


# -------------------------------------------------
# 2. دوال التعامل مع قاعدة البيانات
# -------------------------------------------------

def get_due_one_time_schedules(db_cursor, limit=ONE_TIME_BATCH_LIMIT):
    """
    One-shot rows store an absolute unix timestamp in `tim`.
    timezone_set is display metadata only — do not filter on it or rows with
    empty / unexpected timezone values stay stuck until a process restart.
    """
    current_timestamp = int(time.time()) + 20

    query = """
        SELECT s.id, s.idbot, s.command, s.tim
        FROM `Schedules` s
        JOIN `bots` b ON b.bot_id = s.idbot
        WHERE s.tim <= %s AND b.status = 'active' AND b.timers_active = 1
        ORDER BY s.tim ASC
        LIMIT %s
    """
    try:
        db_cursor.execute(query, (current_timestamp, int(limit)))
        return db_cursor.fetchall()
    except mysql.connector.Error as err:
        logging.error("Error fetching due one-time schedules: %s", err)
        print(f"Error fetching due one-time schedules: {err}", file=sys.stderr)
        return []


def get_due_recurring_schedules(db_cursor, timezone_name_short, timezone_name_full):
    """
    جلب المهام المكررة (حسب الأيام) المستحقة حالياً من جدول `Schedule` (بالمفرد).
    """
    try:
        tz = pytz.timezone(timezone_name_full)
    except Exception:
        tz = pytz.timezone('Asia/Aden')

    # حساب الوقت المحلي للمنطقة الزمنية مع هامش أمان 20 ثانية
    local_dt = datetime.datetime.now(tz) + datetime.timedelta(seconds=20)
    day_name = local_dt.strftime('%A')
    if day_name not in VALID_DAYS:
        return []

    time_variations = get_time_variations(local_dt)
    placeholders = ', '.join(['%s'] * len(time_variations))

    query = f"""
        SELECT sc.idkey, sc.idbot, sc.command, sc.botusr, sc.times
        FROM `Schedule` sc
        JOIN `bots` b ON b.bot_id = sc.idbot
        WHERE sc.times IN ({placeholders}) 
          AND sc.timezone_set IN (%s, %s) 
          AND sc.`{day_name}` = '✅'
          AND b.status = 'active'
          AND b.timers_active = 1
    """
    params = tuple(time_variations) + (timezone_name_short, timezone_name_full)

    try:
        db_cursor.execute(query, params)
        rows = db_cursor.fetchall()
        due = []
        minute_bucket = local_dt.strftime('%Y-%m-%d %H:%M')

        for row in rows:
            idkey = row[0]
            cache_key = f"rec:{idkey}:{minute_bucket}"
            if cache_key in _processed_cache:
                continue
            due.append((row, cache_key))

        return due
    except mysql.connector.Error as err:
        print(f"Error fetching recurring schedules for {timezone_name_short}/{timezone_name_full}: {err}", file=sys.stderr)
        return []


def get_due_feature_tasks(db_cursor, timezone_name_short, timezone_name_full):
    """
    جلب مهام المراقبة والرفع التلقائي (timspy / timlft) من جدول `features`.
    """
    try:
        tz = pytz.timezone(timezone_name_full)
    except Exception:
        tz = pytz.timezone('Asia/Aden')

    local_dt = datetime.datetime.now(tz) + datetime.timedelta(seconds=20)
    time_variations = get_time_variations(local_dt)
    placeholders = ', '.join(['%s'] * len(time_variations))
    minute_bucket = local_dt.strftime('%Y-%m-%d %H:%M')
    due = []

    # 1. timspy (spy)
    try:
        query_spy = f"""
            SELECT f.idbot, f.timspy 
            FROM `features` f
            JOIN `bots` b ON b.bot_id = f.idbot
            WHERE f.timspy IN ({placeholders}) 
              AND f.list = 'true' 
              AND f.spy = '✅'
              AND b.status = 'active'
              AND b.timers_active = 1
        """
        db_cursor.execute(query_spy, tuple(time_variations))
        spy_rows = db_cursor.fetchall()
        for r in spy_rows:
            idbot = r[0]
            cache_key = f"feat:spy:{idbot}:{minute_bucket}"
            if cache_key not in _processed_cache:
                due.append((idbot, 'spy', cache_key))
    except mysql.connector.Error:
        pass

    # 2. timlft (lift)
    try:
        query_lift = f"""
            SELECT f.idbot, f.timlft 
            FROM `features` f
            JOIN `bots` b ON b.bot_id = f.idbot
            WHERE f.timlft IN ({placeholders}) 
              AND f.list = 'true' 
              AND f.lift = '✅'
              AND b.status = 'active'
              AND b.timers_active = 1
        """
        db_cursor.execute(query_lift, tuple(time_variations))
        lift_rows = db_cursor.fetchall()
        for r in lift_rows:
            idbot = r[0]
            cache_key = f"feat:lift:{idbot}:{minute_bucket}"
            if cache_key not in _processed_cache:
                due.append((idbot, 'lift', cache_key))
    except mysql.connector.Error:
        pass

    return due


def move_to_execution_table(db_cursor, idbot, command, count=0, execution_timestamp=None):
    """
    إضافة المهمة إلى جدول التنفيذ `ext_tim`.
    """
    command_final = clean_command(command)
    if execution_timestamp is None:
        execution_timestamp = int(time.time())

    query = """
        INSERT INTO ext_tim (idbot, updated_at, command, Count) 
        VALUES (%s, %s, %s, %s)
    """
    try:
        db_cursor.execute(query, (idbot, execution_timestamp, command_final, count))
        return True
    except mysql.connector.Error:
        # المحاولة بدون عمود Count في حال كانت النسخة القديمة من الجدول
        try:
            query_fallback = """
                INSERT INTO ext_tim (idbot, updated_at, command) 
                VALUES (%s, %s, %s)
            """
            db_cursor.execute(query_fallback, (idbot, execution_timestamp, command_final))
            return True
        except mysql.connector.Error as err2:
            print(f"Error inserting command '{command_final}' for bot {idbot} into ext_tim: {err2}", file=sys.stderr)
            return False


def delete_from_schedules(db_cursor, schedule_id):
    """
    حذف المهمة الفردية من جدول `Schedules` بعد نقلها إلى جدول التنفيذ.
    """
    query = "DELETE FROM `Schedules` WHERE id = %s"
    try:
        db_cursor.execute(query, (schedule_id,))
    except mysql.connector.Error as err:
        print(f"Error deleting schedule {schedule_id}: {err}", file=sys.stderr)


# -------------------------------------------------
# 3. الدالة الرئيسية للمعالجة
# -------------------------------------------------

def process_all_schedules():
    """
    الدالة الرئيسية التي تقوم بفحص ومعالجة التواقيت الفردية والمكررة والمهام التلقائية ونقلها إلى ext_tim.
    """
    _clean_expired_cache()
    processed_count = 0

    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # One-shot timestamps are UTC-absolute — process once, not per timezone.
        due_one_time = get_due_one_time_schedules(cursor)
        if due_one_time:
            for schedule in due_one_time:
                schedule_id, idbot, command, tim = schedule
                if move_to_execution_table(cursor, idbot, command, execution_timestamp=tim):
                    delete_from_schedules(cursor, schedule_id)
                    processed_count += 1
                    logging.info(
                        "[One-Time] Moved schedule ID %s (bot: %s, cmd: %r) to ext_tim with timestamp %s",
                        schedule_id, idbot, command, tim,
                    )
                    print(f"  [One-Time] Moved schedule ID {schedule_id} (bot: {idbot}, cmd: '{command}', tim: {tim}) to ext_tim")
            conn.commit()

        for tz_full_name, tz_short_name in SUPPORTED_TIMEZONES.items():
            # 2. معالجة التواقيت المكررة (Schedule)
            due_recurring = get_due_recurring_schedules(cursor, tz_short_name, tz_full_name)
            if due_recurring:
                for row, cache_key in due_recurring:
                    idkey, idbot, command, botusr, times = row
                    if move_to_execution_table(cursor, idbot, command):
                        _processed_cache[cache_key] = time.time()
                        processed_count += 1
                        print(f"  [Recurring] Moved schedule idkey {idkey} @{botusr} (bot: {idbot}, cmd: '{command}', time: '{times}') to ext_tim")

            # 3. معالجة المهام التلقائية (features: spy / lift)
            due_features = get_due_feature_tasks(cursor, tz_short_name, tz_full_name)
            if due_features:
                for idbot, command, cache_key in due_features:
                    if move_to_execution_table(cursor, idbot, command):
                        _processed_cache[cache_key] = time.time()
                        processed_count += 1
                        print(f"  [Feature] Moved auto task '{command}' for bot {idbot} to ext_tim")

        conn.commit()
        if processed_count:
            logging.info("Promoted %s due schedule(s) to ext_tim", processed_count)

    except mysql.connector.Error as err:
        logging.error("Database connection error in schedules_processor: %s", err)
        print(f"Database connection error in schedules_processor: {err}", file=sys.stderr)
        if 'conn' in locals() and conn.is_connected():
            conn.rollback()
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()


if __name__ == "__main__":
    process_all_schedules()

