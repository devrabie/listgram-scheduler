import os
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    'host': os.getenv('DB_HOST', '158.220.123.1'),
    'user': os.getenv('DB_USER', 'Drlistat_bot'),
    'password': os.getenv('DB_PASSWORD', 'jsa(vsE(qKLbP7VX'),
    'database': os.getenv('DB_NAME', 'Drlistat_bot')
}

TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', 'your_bot_token')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', 'your_chat_id')