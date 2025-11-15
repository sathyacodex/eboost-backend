from celery import shared_task
import requests
from django.core.mail import EmailMessage
import logging
import time
import os
from django.conf import settings
from pathlib import Path
from django.utils.timezone import now
from redmail import gmail
import os, sys, json
from django.http import  HttpResponse
from pathlib import Path

from reports.function_reports import trigger_carbone_report

logger = logging.getLogger(__name__)
import CONSTANTS
import traceback
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent



@shared_task
def execute_report_schedule(scheduleid):
    print(f"[CELERY] Starting task for schedule_id=,{scheduleid}")
    try:
        
        print(f"[CELERY] Fetched schedule:")
        
        # Uncomment this if needed
        trigger_carbone_report(scheduleid)

        print("[CELERY] Task completed successfully.")
    except Exception as e:
        print(f"[CELERY] Error in task: {str(e)}")
        print(traceback.format_exc())
        

        
      
