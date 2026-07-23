from flask import Flask, render_template
from utils.database import Database
import logging

app = Flask(__name__)

# إعدادات السجل
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.StreamHandler()]
)

# إنشاء مثيل Database
db = Database()

@app.route('/')
def view_logs():
    try:
        connection = db.get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM execution_logs ORDER BY created_at DESC LIMIT 100")
        logs = cursor.fetchall()
        cursor.close()
        connection.close()
        logging.info("Fetched execution logs for display")
        return render_template('logs.html', logs=logs)
    except Exception as e:
        logging.error(f"Error fetching execution logs: {str(e)}")
        return "Error fetching logs", 500

@app.route('/stats')
def view_stats():
    try:
        connection = db.get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
                       SELECT idbot, command, success_count, failure_count, total_duration, last_execution
                       FROM bot_stats
                       WHERE command IN ('spy', 'lift')
                       ORDER BY last_execution DESC
                           LIMIT 50
                       """)
        stats = cursor.fetchall()
        cursor.close()
        connection.close()
        logging.info("Fetched bot stats for display")
        return render_template('stats.html', stats=stats)
    except Exception as e:
        logging.error(f"Error fetching bot stats: {str(e)}")
        return "Error fetching stats", 500

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)

    # app.run(debug=True) # استخدم هذا في بيئة التطوير