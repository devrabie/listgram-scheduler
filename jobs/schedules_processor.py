import mysql.connector
import time
import sys
import os
from dotenv import load_dotenv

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
}

# قائمة المناطق الزمنية وأسماؤها المختصرة والكاملة
SUPPORTED_TIMEZONES = {
    'Asia/Aden': 'Aden',
    'Asia/Baghdad': 'Baghdad',
    'Asia/Riyadh': 'Riyadh',
    'Asia/Gaza': 'Gaza',
    'Asia/Damascus': 'Damascus',
    'Asia/Amman': 'Amman',
    'Africa/Khartoum': 'Khartoum',
    'Africa/Cairo': 'Cairo'
}

# -------------------------------------------------
# 2. دوال التعامل مع قاعدة البيانات
# -------------------------------------------------

# تم تعديل هذه الدالة لتقبل الاسم المختصر والكامل
def get_due_schedules(db_cursor, timezone_name_short, timezone_name_full):
    """
    جلب المهام التي حان وقت تنفيذها لمنطقة زمنية معينة.
    يتم البحث باستخدام الاسم المختصر (Aden) والاسم الكامل (Asia/Aden).
    """
    # الحصول على الوقت الحالي كـ Unix Timestamp
    current_timestamp = int(time.time()) + 20

    # التعديل: استخدام `IN (%s, %s)` للبحث عن أي من التنسيقين في حقل `timezone_set`
    query = """
        SELECT id, idbot, command 
        FROM `Schedules` 
        WHERE tim <= %s AND timezone_set IN (%s, %s)
    """
    try:
        # تمرير الـ timestamp، ثم الاسم المختصر، ثم الاسم الكامل
        db_cursor.execute(query, (current_timestamp, timezone_name_short, timezone_name_full))
        return db_cursor.fetchall()
    except mysql.connector.Error as err:
        print(f"Error fetching schedules for {timezone_name_short}/{timezone_name_full}: {err}", file=sys.stderr)
        return []

def move_to_execution_table(db_cursor, schedule):
    """
    إضافة المهمة إلى جدول التنفيذ `ext_tim`.
    """
    schedule_id, idbot, command = schedule

    # تنظيف الأمر من الرموز غير المرغوب فيها وتصحيح الأخطاء الإملائية
    command_cleaned = command.replace('>', '').replace('<', '')
    command_final = command_cleaned.replace('حزف', 'حذف').strip()

    # الوقت الذي سيتم إدراجه في جدول التنفيذ
    execution_timestamp = int(time.time()) + 20

    query = """
        INSERT INTO ext_tim (idbot, updated_at, command) 
        VALUES (%s, %s, %s)
    """
    try:
        db_cursor.execute(query, (idbot, execution_timestamp, command_final))
        return True
    except mysql.connector.Error as err:
        print(f"Error inserting schedule {schedule_id} into ext_tim: {err}", file=sys.stderr)
        return False

def delete_from_schedules(db_cursor, schedule_id):
    """
    حذف المهمة من الجدول الأصلي `Schedules` بعد نقلها.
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
    الدالة الرئيسية التي تقوم بتشغيل العملية بأكملها.
    """
    print("Starting schedule processing...")
    processed_count = 0

    try:
        # الاتصال بقاعدة البيانات
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # المرور على كل منطقة زمنية مدعومة
        for tz_full_name, tz_short_name in SUPPORTED_TIMEZONES.items():
            
            # تم تعديل رسالة الطباعة لتظهر كلا الاسمين
            print(f"Checking schedules for: {tz_short_name} (or {tz_full_name})")

            # التعديل: تمرير كل من الاسم الكامل والمختصر للدالة
            due_schedules = get_due_schedules(cursor, tz_short_name, tz_full_name)

            if not due_schedules:
                print(f"-> No due schedules found for {tz_short_name}.")
                continue

            print(f"-> Found {len(due_schedules)} due schedule(s) for {tz_short_name}.")

            # معالجة كل مهمة
            for schedule in due_schedules:
                schedule_id = schedule[0]

                # 1. انقل المهمة إلى جدول التنفيذ
                if move_to_execution_table(cursor, schedule):
                    # 2. إذا نجح النقل، احذفها من الجدول الأصلي
                    delete_from_schedules(cursor, schedule_id)
                    print(f"  - Successfully processed and moved schedule ID: {schedule_id}")
                    processed_count += 1
                else:
                    print(f"  - Failed to move schedule ID: {schedule_id}. Skipping delete.", file=sys.stderr)

            # تطبيق التغييرات على قاعدة البيانات لهذه المنطقة الزمنية
            conn.commit()

    except mysql.connector.Error as err:
        print(f"Database connection error: {err}", file=sys.stderr)
        if 'conn' in locals() and conn.is_connected():
            conn.rollback() # تراجع عن أي تغييرات لم يتم تطبيقها
    finally:
        # إغلاق الاتصال دائمًا في النهاية
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()
            print(f"\nProcessing finished. Total schedules moved: {processed_count}.")
            print("Database connection closed.")

# -------------------------------------------------
# 4. نقطة انطلاق السكريبت
# -------------------------------------------------
if __name__ == "__main__":
    process_all_schedules()
