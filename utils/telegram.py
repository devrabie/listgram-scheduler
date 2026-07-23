import logging
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from utils.telegram_bot import TelegramBot

# logging.basicConfig(filename='scheduler.log', level=logging.INFO,
#                     format='%(asctime)s - %(levelname)s - %(message)s')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)


class Telegram:
    def __init__(self):
        self.bot = TelegramBot(token=TELEGRAM_BOT_TOKEN)

    def send_message(self, message):
        try:
            data = {
                'chat_id': TELEGRAM_CHAT_ID,
                'text': message,
                'parse_mode': 'HTML'
            }
            self.bot.send_message(data)
            logging.info(f"Telegram message sent: {message}")
        except Exception as e:
            logging.error(f"Error sending Telegram message: {str(e)}")