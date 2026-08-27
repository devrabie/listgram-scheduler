"""
schedules_processor.py - Root wrapper for jobs/schedules_processor.py
"""
from jobs.schedules_processor import (
    process_all_schedules,
    get_due_one_time_schedules,
    get_due_recurring_schedules,
    get_due_feature_tasks,
    move_to_execution_table,
    delete_from_schedules,
    clean_command,
    SUPPORTED_TIMEZONES,
)

if __name__ == "__main__":
    process_all_schedules()

