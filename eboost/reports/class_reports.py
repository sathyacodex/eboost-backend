from django.db.models import F
from rest_framework import viewsets, status, generics
from .function_reports import sync_report_schedule_task
from .serializers import ReportScheduleSerializer, ReportLogSerializer

from datetime import datetime, timedelta
from sharedapp.models import ReportSchedule, ReportTemplate, ReportLog
from django_celery_beat.models import CrontabSchedule, PeriodicTask

from client.models import DataTable,Sites

from tenant.models import Tenant
from django_tenants.utils import schema_context
from micro_apis.serializers import BasicSiteSerializer
from utils.functions import convert_django_objs_to_dict, handle_customer_notfound
from loguru import logger


class ReportScheduleViewSet(viewsets.ModelViewSet):
    """
    CRUD for ReportSchedule model, synchronized with django-celery-beat.
    """

    serializer_class = ReportScheduleSerializer
    queryset = ReportSchedule.objects.all()

    def get_queryset(self):
        logger.info("Starting queryset filtering for ReportSchedule")

        queryset = super().get_queryset()
        recurrence = self.request.query_params.get("recurrence")
        tenant = self.request.query_params.get("tenant")
        is_periodic = self.request.query_params.get("is_periodic")
        filter_customer_type = self.request.query_params.get("filter_customer_type")
        created_by_customer = self.request.query_params.get("created_by_customer")
        timezoneL = self.request.query_params.get("timezone")

        # Log applied filters
        filters_applied = []

        if recurrence:
            queryset = queryset.filter(recurrence=recurrence)
            filters_applied.append(f"recurrence={recurrence}")

        if tenant:
            queryset = queryset.filter(tenant_names__contains=[tenant])
            filters_applied.append(f"tenant={tenant}")

        if is_periodic is not None:
            if is_periodic.lower() == "true":
                queryset = queryset.filter(is_periodic=True)
                filters_applied.append("is_periodic=True")
            elif is_periodic.lower() == "false":
                queryset = queryset.filter(is_periodic=False)
                filters_applied.append("is_periodic=False")

        if filter_customer_type:
            queryset = queryset.filter(filter_customer_type=filter_customer_type)
            filters_applied.append(f"filter_customer_type={filter_customer_type}")

        if created_by_customer:
            queryset = queryset.filter(created_by_customer=created_by_customer)
            filters_applied.append(f"created_by_customer={created_by_customer}")

        if filters_applied:
            logger.info(f"Applied filters: {', '.join(filters_applied)}")
        else:
            logger.info("No filters applied, returning all ReportSchedule objects")

        logger.info(f"Queryset filtering completed, found {queryset.count()} records")
        return queryset

    def perform_create(self, serializer):
        logger.info("Starting ReportSchedule creation")

        created_by_customer = self.request.data.get("created_by_customer")
        filter_customer_type = self.request.data.get("filter_customer_type")

        logger.debug(
            f"Creation parameters: created_by_customer={created_by_customer}, filter_customer_type={filter_customer_type}")

        schedule = serializer.save(
            created_by_customer=created_by_customer,
            filter_customer_type=filter_customer_type,
        )

        logger.info(f"ReportSchedule created with ID: {schedule.id}")
        logger.debug(
            f"Schedule details: hour={schedule.hour}, recurrence={schedule.recurrence}, is_active={schedule.is_active}, is_periodic={schedule.is_periodic}")

        logger.info(f"Syncing Celery task for schedule ID: {schedule.id}")
        sync_report_schedule_task(
            schedule.id,
            schedule.hour,
            schedule.recurrence,
            schedule.is_active,
            schedule.is_periodic,
        )
        logger.info(f"Successfully created and synchronized ReportSchedule ID: {schedule.id}")

    def perform_update(self, serializer):
        schedule_id = serializer.instance.id if serializer.instance else "unknown"
        logger.info(f"Starting ReportSchedule update for ID: {schedule_id}")

        created_by_customer = self.request.data.get("created_by_customer")
        filter_customer_type = self.request.data.get("filter_customer_type")

        logger.debug(
            f"Update parameters: created_by_customer={created_by_customer}, filter_customer_type={filter_customer_type}")

        schedule = serializer.save(
            created_by_customer=created_by_customer,
            filter_customer_type=filter_customer_type,
        )

        logger.info(f"ReportSchedule updated with ID: {schedule.id}")
        logger.debug(
            f"Updated schedule details: hour={schedule.hour}, recurrence={schedule.recurrence}, is_active={schedule.is_active}, is_periodic={schedule.is_periodic}")

        logger.info(f"Re-syncing Celery task for updated schedule ID: {schedule.id}")
        sync_report_schedule_task(
            schedule.id,
            schedule.hour,
            schedule.recurrence,
            schedule.is_active,
            schedule.is_periodic,
        )
        logger.info(f"Successfully updated and synchronized ReportSchedule ID: {schedule.id}")

    def perform_destroy(self, instance):
        schedule_id = instance.id
        task_name = f"report-schedule-{instance.id}"

        logger.info(f"Starting ReportSchedule deletion for ID: {schedule_id}")
        logger.debug(f"Associated Celery task name: {task_name}")

        # Delete the periodic task first
        deleted_tasks = PeriodicTask.objects.filter(name=task_name).delete()
        logger.info(f"Deleted {deleted_tasks[0]} Celery periodic task(s) with name: {task_name}")

        instance.delete()
        logger.info(f"Successfully deleted ReportSchedule ID: {schedule_id} and associated Celery task")


class ReportLogListView(generics.ListAPIView):
    serializer_class = ReportLogSerializer

    def get_queryset(self):
        logger.info("Starting ReportLog queryset retrieval")

        queryset = (
            ReportLog.objects.select_related("report_schedule")
            .all()
            .order_by("-created_at")
        )

        logger.debug("Base queryset created with select_related and ordered by -created_at")

        report_schedule_id = self.request.query_params.get("report_schedule")

        if report_schedule_id:
            queryset = queryset.filter(report_schedule_id=report_schedule_id)
            logger.info(f"Applied report_schedule filter: {report_schedule_id}")
        else:
            logger.info("No report_schedule filter applied, returning all ReportLog records")

        logger.info(f"ReportLog queryset completed, found {queryset.count()} records")

        return queryset


