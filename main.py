import logging
from datetime import datetime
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


def _safe_process_all_schedules():
    try:
        process_all_schedules()
    except Exception:
        logging.exception("process_all_schedules failed")


def main():
    logging.info("Starting the application...")
    
    # Initialize the scheduler
    scheduler = BackgroundScheduler()
    # Run immediately on start so overdue one-shots are promoted, then every 10s.
    # misfire_grace_time avoids silently dropping a cycle if a previous run ran long.
    scheduler.add_job(
        _safe_process_all_schedules,
        'interval',
        seconds=10,
        id='process_all_schedules',
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=120,
        next_run_time=datetime.now(),
    )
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
