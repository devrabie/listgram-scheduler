import logging
from jobs.executor import Executor
from jobs.schedules_processor import process_all_schedules
from apscheduler.schedulers.background import BackgroundScheduler

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

def main():
    logging.info("Starting the application...")
    
    # Initialize the scheduler
    scheduler = BackgroundScheduler()
    # Schedule the job to run every 10 seconds
    scheduler.add_job(process_all_schedules, 'interval', seconds=10)
    scheduler.start()
    logging.info("Schedules processor job has been scheduled to run every 10 seconds.")

    try:
        executor = Executor()
        logging.info("Executor initialized successfully.")
        executor.start()
    except (KeyboardInterrupt, SystemExit):
        logging.info("Shutting down the application...")
        scheduler.shutdown()
        executor.db.close()
        executor.executor.shutdown()
        logging.info("Executor and scheduler stopped.")
    except Exception as e:
        logging.error(f"Unexpected error: {str(e)}")
        scheduler.shutdown()
        raise

if __name__ == "__main__":
    main()
