from django.urls import path
from reports import views

# from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .class_reports import ReportScheduleViewSet, ReportLogListView
from .function_reports import create_carbone_template, list_carbone_templates, fetch_report_schedules, \
    download_carbone_report_now, downloadReportFromLog, triggerCarboneReportNow, update_report_schedule_status, \
    delete_report_schedule, archive_report_schedule

router = DefaultRouter()
router.register(r'report_schedules', ReportScheduleViewSet, basename='report-schedule')
urlpatterns = [
    path(
        "global_report_data/",
        views.global_datatable_report,
        name="maintenance report email",
        ),
      
        # url to create carbone templates
        path("createCarboneTemplate/", create_carbone_template, name="create_carbone_template"),
        path(
        "listCarboneTemplates/", 
        list_carbone_templates,  # Or use ReportTemplateListView if using CBV
        name="list_carbone_templates"
    ),
            # include DRF router endpoints
        path("", include(router.urls)),
        # path("fetch_report_schedules/", utils.fetch_report_schedules, name="fetch_report_schedules"),
        path("fetch_report_schedules/", fetch_report_schedules, name="fetch_report_schedules"),
        # downloadreport now
        path("download_report/", download_carbone_report_now, name="downloadreport"),
        # download logged report
        path("downloadReportFromLog/", downloadReportFromLog, name="downloadReportFromLog"),
        path("report_logs/",ReportLogListView.as_view(), name="report_logs"),
        path("triggerReportNow/<int:schedule_id>/", triggerCarboneReportNow, name="trigger_carbone_report"),
        path("updateScheduleStatus/<int:schedule_id>/", update_report_schedule_status, name="trigger_carbone_report"),
        path("delete_report/<int:schedule_id>/", delete_report_schedule, name="delete_report_schedule"),
        path("archive_report/<int:schedule_id>/", archive_report_schedule, name="archive_report_schedule"),
        
]
