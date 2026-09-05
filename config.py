import os
from dotenv import load_dotenv

load_dotenv()

_db_user = os.getenv('DB_USER', '')
_db_password = os.getenv('DB_PASSWORD', '')
_db_name = os.getenv('DB_NAME', os.getenv('DB_DATABASE', ''))

if not _db_user or not _db_password or not _db_name:
    raise RuntimeError(
        'DB_USER, DB_PASSWORD, and DB_NAME (or DB_DATABASE) must be set in the environment'
    )

DB_CONFIG = {
    'host': os.getenv('DB_HOST', '127.0.0.1'),
    'user': _db_user,
    'password': _db_password,
    'database': _db_name,
    'connection_timeout': int(os.getenv('DB_CONNECT_TIMEOUT', '10')),
}

TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', '')

# Shared secret required by bot-factory cron.php web triggers
CRON_SECRET = os.getenv('CRON_SECRET', '')

CRON_URL_TEMPLATES = {
    'publish': os.getenv(
        'CRON_URL_PUBLISH',
        'https://snd.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
    ),
    'spy': os.getenv(
        'CRON_URL_SPY',
        'https://spy.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
    ),
    'lift': os.getenv(
        'CRON_URL_LIFT',
        'https://lift.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
    ),
    'sndpost': os.getenv(
        'CRON_URL_SNDPOST',
        'https://sndpost.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
    ),
    'default': os.getenv(
        'CRON_URL_DEFAULT',
        'https://cron.listgram.org/LestaSrc/dev/{idbot}/cron.php?Command={command}&update_id={id}',
    ),
}

HTTP_TIMEOUT = float(os.getenv('CRON_HTTP_TIMEOUT', '30'))
HTTP_CONNECT_TIMEOUT = float(os.getenv('CRON_HTTP_CONNECT_TIMEOUT', '5'))
MAX_CONCURRENT_TASKS = int(os.getenv('MAX_CONCURRENT_TASKS', '5'))
# mysql.connector cap is 32. Keep spare slots so fetch/delete/log survive a burst.
DB_POOL_SIZE = min(32, max(int(os.getenv('DB_POOL_SIZE', '16')), MAX_CONCURRENT_TASKS + 6))
ONE_TIME_BATCH_LIMIT = int(os.getenv('ONE_TIME_BATCH_LIMIT', '80'))
# Delay between sequential tasks for the SAME bot (prevents lock collisions in bot-factory)
BOT_COOLDOWN_SECONDS = float(os.getenv('BOT_COOLDOWN_SECONDS', '15.0'))

FACTORY_QUEUE_TABLES = (
    'ext_up',
    'ext_up_pro',
)
