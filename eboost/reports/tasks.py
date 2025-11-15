# reports/tasks.py
from celery import shared_task
from loguru import logger
from sharedapp.models import ReportSchedule
from utils import trigger_carbone_report
import traceback



# @shared_task
# def execute_report_schedule(scheduleid):
#     print(f"[CELERY] Starting task for schedule_id=,{scheduleid}")
#     try:
        
#         print(f"[CELERY] Fetched schedule:")
        
#         # Uncomment this if needed
#         # trigger_carbone_report(schedule_id)

#         print("[CELERY] Task completed successfully.")
#     except Exception as e:
#         print(f"[CELERY] Error in task: {str(e)}")
#         print(traceback.format_exc())
        

        
      
