import base64
from datetime import datetime,timezone
import traceback

import CONSTANTS
import requests
from croniter import croniter
from django.http import HttpResponse
from loguru import logger
from rest_framework.decorators import api_view

from .helpers import WeeklyData
from .helpers import convert_history_urls_to_links, convert_excel_history_to_hyperlinks, convert_html_to_pdf, \
    get_customer_name_from_type, get_report_title_and_logo, get_payload_config, get_week_dates, \
    structure_weekly_payload, structure_location_payload, structure_payload, log_report_generation
from micro_apis.views import site_location_report, fuel_consumption_report, transform_to_simple_array
from sharedapp.models import ReportSchedule, ReportTemplate, ReportLog
from redmail import gmail

from django.http import JsonResponse, HttpResponse
from rest_framework.response import Response
from rest_framework import viewsets, status, generics

from django.test import RequestFactory
from django.utils.timezone import now
import json
from xhtml2pdf import pisa
from io import BytesIO
from email.utils import formataddr
import pytz
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django_celery_beat.models import CrontabSchedule, PeriodicTask
from rest_framework.request import Request
from django.utils.timezone import now
from .serializers import ReportScheduleSerializer, ReportLogSerializer

utc = pytz.utc
pst = pytz.timezone("US/Pacific")

from loguru import logger


def generateCarboneReportCelery(
        template_type, carbone_template_id, carbonePayloadData, report_name
):
    logger.info(f"Starting Carbone report generation: report_name={report_name}, template_type={template_type}")
    logger.debug(
        f"Parameters: carbone_template_id={carbone_template_id}, payload_keys={list(carbonePayloadData.keys()) if carbonePayloadData else []}")

    try:
        is_html_to_pdf = False
        if template_type == "pdf" and report_name == "DailyVehicleLocation":
            logger.info("Converting PDF template to HTML for DailyVehicleLocation report")
            template_type = "html"
            template_id = CONSTANTS.HTMLTOPDF_CARBONEID
            is_html_to_pdf = True
            logger.debug(f"Using HTML to PDF conversion with template_id: {template_id}")
        else:
            template_id = carbone_template_id
            logger.debug(f"Using original template_id: {template_id}")

        generate_url = f"{CONSTANTS.CARBONE_API_URL}render/{template_id}"
        logger.debug(f"Carbone API URL: {generate_url}")

        apiheaders = {
            "Authorization": f"Bearer {CONSTANTS.CARBONE_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "carbone-version": "5",
        }
        logger.debug("API headers prepared for Carbone request")

        # Extract the 'data' dictionary from the payload
        carbone_data = carbonePayloadData.get("data", {}).copy()
        carbone_data["custom_logo"] = carbonePayloadData.get("custom_logo")
        carbone_data["pioneer_logo"] = carbonePayloadData.get("pioneer_logo")
        carbone_data["reportDateTime"] = carbonePayloadData.get("reportDateTime")
        carbone_data["title"] = carbonePayloadData.get("report_title")
        carbone_data["end_date"] = carbonePayloadData.get("end_date")
        carbone_data["start_date"] = carbonePayloadData.get("start_date")
        logger.debug("Basic carbone_data structure prepared")

        if (
                (
                        (template_type == "html" or template_type == "htmlInline")
                        and report_name == "DailyAlarmStatus"
                )
                or (
                (template_type == "html" or template_type == "htmlInline")
                and report_name == "DailySystemStatus"
        )
                or (
                (template_type == "html" or template_type == "htmlInline")
                and report_name == "DailyVehicleLocation"
        )
                or (
                (template_type == "html" or template_type == "htmlInline")
                and report_name == "FuelLevel"
        )
                or (
                (template_type == "html" or template_type == "htmlInline")
                and report_name == "EngineHours"
        )
                or (
                (template_type == "html" or template_type == "htmlInline")
                and report_name == "WeeklyEnergyUsage"
        )
        ):
            logger.info(f"Processing HTML template data transformation for report: {report_name}")

            input_data = carbonePayloadData
            error_fields = {
                "Common Alarm",
                "Battery Charge Alarm",
                "Warning Alarm",
                "Shutdown Alarm",
                "System Not Ready",
                "Emergency Stop",
                "High Engine Temp",
                "Low Coolant Temp",
                "Not in Auto",
                "Over Crank",
                "Over Speed",
            }
            warning_fields = {
                "High Battery Volts",
                "Low Battery Volts",
                "Low Coolant Level",
                "Oil Pressure Low",
                "Pre High Engine Temp",
                "Pre Low Oil Pressure",
            }
            logger.debug(f"Defined {len(error_fields)} error fields and {len(warning_fields)} warning fields")

            # Get original headers - exclude first header (Device) for DailySystemStatus and DailyAlarmStatus
            if report_name in ["DailySystemStatus", "DailyAlarmStatus"]:
                original_headers = input_data["data"]["headers"][1:]
                logger.debug(f"Excluding first header for {report_name}, remaining headers: {len(original_headers)}")
            else:
                original_headers = input_data["data"]["headers"]
                logger.debug(f"Using all headers for {report_name}: {len(original_headers)}")

            # Construct headers list with types
            headers = []
            errorCount = 0
            warningCount = 0
            if report_name == "DailyAlarmStatus":
                logger.info("Processing DailyAlarmStatus headers with error/warning classification")
                for name in original_headers:
                    if name in error_fields:
                        headers.append({"name": name, "type": "error"})
                        errorCount += 1
                    elif name in warning_fields:
                        headers.append({"name": name, "type": "warning"})
                        warningCount += 1
                logger.info(f"Classified headers: {errorCount} errors, {warningCount} warnings")

            elif report_name in [
                "DailySystemStatus",
                "FuelLevel",
                "EngineHours",
                "DailyVehicleLocation",
                "WeeklyEnergyUsage",
            ]:
                logger.info(f"Processing standard headers for {report_name}")
                for name in original_headers:
                    headers.append({"name": name})
                logger.debug(f"Created {len(headers)} standard headers")

            # Flatten the sample data
            logger.info("Starting sample data flattening process")

            try:
                reports = input_data.get("data", {}).get("reports", [])
                logger.debug(f"Found {len(reports)} reports in input data")

                # Handle WeeklyEnergyUsage format differently
                if report_name == "WeeklyEnergyUsage":
                    logger.info("Processing WeeklyEnergyUsage with special multi-date structure")
                    # For WeeklyEnergyUsage, we need to flatten the multi-date structure
                    device_data = {}

                    # Group data by device name
                    for report in reports:
                        date = report.get("date")
                        samples = report.get("sample", [])
                        logger.debug(f"Processing date {date} with {len(samples)} samples")

                        for sample in samples:
                            sample_data = sample.get("data", [])
                            if (
                                    len(sample_data) >= 4
                            ):  # Device, Date, Fuel Level, Engine Hours
                                device_name = sample_data[0]
                                received_date = sample_data[1]
                                fuel_level = sample_data[2]
                                engine_hours = sample_data[3]

                                # Create a unique key for each device-date combination
                                key = f"{device_name}_{received_date}"

                                if key not in device_data:
                                    device_data[key] = {
                                        "device": device_name,
                                        "received_date": received_date,
                                        "fuel_level": fuel_level,
                                        "engine_hours": engine_hours,
                                    }

                    logger.info(f"Grouped data into {len(device_data)} unique device-date combinations")

                    # Convert to the expected format
                    data = []
                    for key, device_info in device_data.items():
                        data.append(
                            {
                                "values": [
                                    {"value": device_info["device"]},
                                    {"value": device_info["received_date"]},
                                    {"value": device_info["fuel_level"]},
                                    {"value": device_info["engine_hours"]},
                                ]
                            }
                        )
                    logger.info(f"Transformed WeeklyEnergyUsage data: {len(data)} records")

                else:
                    logger.info(f"Processing standard report format for {report_name}")
                    # Handle other report types (FuelLevel, EngineHours, etc.)
                    if reports:
                        samples = reports[0].get("sample", [])
                        logger.debug(f"Using first report with {len(samples)} samples")

                        data = [
                            {
                                "values": [
                                    {"value": val} for val in sample.get("data", [])
                                ]
                            }
                            for sample in samples
                        ]
                        logger.info(f"Transformed standard data: {len(data)} records")
                    else:
                        samples = []
                        data = []
                        logger.warning("No reports found in input data, using empty data")

            except (IndexError, TypeError) as e:
                logger.error(f"Error during sample data flattening: {e}")
                samples = []
                data = []

            # Final transformed output
            output = {
                "custom_logo": input_data["custom_logo"],
                "pioneer_logo": input_data["pioneer_logo"],
                "report_title": input_data["report_title"],
                "reportDateTime": input_data["reportDateTime"],
                "errorCount": errorCount,
                "warningCount": warningCount,
                "headers": headers,
                "data": data,
            }
            logger.info(f"Created transformed output with {len(data)} data records")

            # Add start and end dates for WeeklyEnergyUsage report
            if report_name == "WeeklyEnergyUsage":
                output["startDate"] = input_data.get("start_date", "")
                output["endDate"] = input_data.get("end_date", "")
                logger.debug(f"Added date range for WeeklyEnergyUsage: {output['startDate']} to {output['endDate']}")

            carbone_data = output
            logger.info("Data transformation completed for HTML template")

        # Conditionally remove 'date' from each report entry if criteria are met
        if (
                template_type == "html" or template_type == "htmlInline"
        ) and report_name == "AllDevice_EH":
            logger.info("Processing AllDevice_EH HTML template modifications")
            reports = carbone_data.get("reports", [])

            for report in reports:
                values = report.get("values", {})
            logger.debug(f"Processed {len(reports)} reports for AllDevice_EH")

        # Convert htmlInline to html for Carbone API compatibility
        convert_to_type = "html" if template_type == "htmlInline" else template_type
        if template_type == "htmlInline":
            logger.debug("Converting htmlInline to html for Carbone API compatibility")

        carbone_payload = {
            "template": {"excel": {"mergeCells": True, "mergeOn": "date"}},
            "convertTo": convert_to_type,
            "data": carbone_data,
        }
        logger.info(f"Prepared Carbone payload with convertTo: {convert_to_type}")

        # raise ValueError("No renderId received from Carbone API.")
        logger.info("Sending request to Carbone API for report generation")
        response = requests.post(generate_url, json=carbone_payload, headers=apiheaders)
        logger.info(f"Carbone API response status: {response.status_code}")

        if response.status_code != 200:
            logger.error(f"Carbone API request failed with status {response.status_code}: {response.text}")
            raise ValueError(f"Report generation failed. Response: {response.text}")

        render_id = response.json().get("data", {}).get("renderId")
        if not render_id:
            logger.error("No renderId received from Carbone API response")
            raise ValueError("No renderId received from Carbone API.")

        logger.info(f"Received renderId from Carbone: {render_id}")

        # Download the report
        report_url = f"{CONSTANTS.CARBONE_API_URL}render/{render_id}"
        logger.info(f"Downloading report from: {report_url}")

        report_response = requests.get(report_url, headers=apiheaders)
        logger.info(f"Report download response status: {report_response.status_code}")

        if report_response.status_code != 200:
            logger.error(f"Report download failed with status {report_response.status_code}: {report_response.text}")
            raise ValueError(
                f"Failed to download report. Response: {report_response.text}"
            )

        report_content = report_response.content
        logger.info(f"Successfully downloaded report content: {len(report_content)} bytes")

        if (template_type == "html" or template_type == "htmlInline") and report_name == "DailyVehicleLocation":
            logger.info("Converting history URLs to links for DailyVehicleLocation HTML report")
            modified_html = convert_history_urls_to_links(
                report_content.decode("utf-8")
            )
            report_content = modified_html.encode("utf-8")
            logger.debug("HTML URL conversion completed")

        if is_html_to_pdf:
            logger.info("Converting HTML content to PDF")
            report_content = convert_html_to_pdf(report_content)
            template_type = "pdf"
            logger.info("HTML to PDF conversion completed")

        elif template_type == "xlsx" and report_name == "DailyVehicleLocation":
            logger.info("Converting Excel history to hyperlinks for DailyVehicleLocation")
            report_content = convert_excel_history_to_hyperlinks(report_content)
            logger.debug("Excel hyperlink conversion completed")

        logger.info(f"Report generation completed successfully: type={template_type}, size={len(report_content)} bytes")
        return {"path": "", "content": report_content, "templateType": template_type}

    except Exception as e:
        logger.error(f"Error in generateCarboneReportCelery: {e}")
        raise  # Let the caller handle the error


def getCarbonePayloadForReport(
        template_type, report_name, schedule, filter_customer_type
):
    logger.info(f"Starting payload generation for report: {report_name}, template_type: {template_type}")
    logger.debug(f"Parameters: schedule={schedule}, filter_customer_type={filter_customer_type}")

    try:
        logger.info("Getting report title and logo configuration")
        titletext, logo_url, pioneer_logo = get_report_title_and_logo(
            filter_customer_type, report_name
        )
        logger.debug(f"Retrieved title: {titletext}, logo_url: {logo_url}")

        logger.info("Getting payload configuration")
        payload_config = get_payload_config(filter_customer_type, logo_url)

        config = payload_config.get(report_name)
        if not config:
            logger.error(f"No configuration found for report: {report_name}")
            return ""

        logger.info(f"Found configuration for {report_name}")
        logger.debug(f"Config keys: {list(config.keys())}")

        data_fn = config["data_fn"]
        logger.debug(f"Data function retrieved: {data_fn.__name__ if hasattr(data_fn, '__name__') else 'anonymous'}")

    except Exception as e:
        logger.error(f"Error in getCarbonePayloadForReport configuration: {e}")
        print(f"DEBUG: getCarbonePayloadForReport - Exception: {e}")
        return ""

    if report_name == "WeeklyEnergyUsage":
        logger.info("Processing WeeklyEnergyUsage report with date range calculation")
        values = config["value_names"]
        start_date, end_date = get_week_dates()  # <<--- define here
        logger.info(f"Week date range: {start_date} to {end_date}")

        logger.info("Creating WeeklyData object")
        json_dataUnserialized = WeeklyData(
            start_date=start_date,
            end_date=end_date,
            # start_date="2025-04-17", end_date="2025-04-18",
            customer=config["customer"],
            target_time="10:00:00",
            value_name=values,
        )
        logger.debug(f"WeeklyData created for customer: {config['customer']}")

        json_data = json_dataUnserialized.to_serialized_json()
        logger.info("WeeklyData serialized to JSON")

        carbone_payload_data = structure_weekly_payload(
            data=json_data,
            custom_logo=config["logo"],
            schedule=schedule,
            template_type=template_type,
            pioneer_logo=pioneer_logo,
            report_name=report_name,
            titletext=titletext,
            filter_customer_type=filter_customer_type,
        )
        carbone_payload_data["start_date"] = start_date
        carbone_payload_data["end_date"] = end_date
        logger.info("WeeklyEnergyUsage payload structured with date range")

    elif report_name == "DailyVehicleLocation":
        logger.info("Processing DailyVehicleLocation report")
        customer = [config["customer"]]  # Always wrap in list
        logger.debug(f"Customer list: {customer}")

        logger.info("Generating site location report data")
        json_data = site_location_report(customers=customer)
        logger.info("Site location report data generated")

        carbone_payload_data = structure_location_payload(
            data=json_data,
            custom_logo=config["logo"],
            schedule=schedule,
            template_type=template_type,
            pioneer_logo=pioneer_logo,
            report_name=report_name,
            titletext=titletext,
        )
        logger.info("DailyVehicleLocation payload structured")

    elif report_name == "FuelConsumptionReport":
        logger.info("Processing FuelConsumptionReport")
        customer = [config["customer"]]  # Always wrap in list
        logger.debug(f"Customer list: {customer}")

        logger.info("Generating fuel consumption report data")
        json_data = fuel_consumption_report(customers=customer)
        logger.info("Fuel consumption report data generated")

        carbone_payload_data = transform_to_simple_array(
            data=json_data,
            custom_logo=config["logo"],
            schedule=schedule,
            template_type=template_type,
            pioneer_logo=pioneer_logo,
            report_name=report_name,
            titletext=titletext,
        )
        logger.info("FuelConsumptionReport payload transformed to simple array")

    else:
        logger.info(f"Processing standard report type: {report_name}")
        logger.debug(f"Using data function with value_names: {config['value_names']}, customer: {config['customer']}")

        json_data = data_fn(config["value_names"], config["customer"])
        logger.info("Standard report data generated")

        # json_data = data_fn(config["value_names"], config["customer"])
        carbone_payload_data = structure_payload(
            data=json_data,
            custom_logo=config["logo"],
            schedule=schedule,
            template_type=template_type,
            pioneer_logo=pioneer_logo,
            report_name=report_name,
            titletext=titletext,
            filter_customer_type=filter_customer_type,
        )
        carbone_payload_data["start_date"] = ""
        carbone_payload_data["end_date"] = ""
        logger.info("Standard report payload structured with empty date range")

    # .................
    logger.info(f"Payload generation completed for {report_name}")
    logger.debug(f"Payload keys: {list(carbone_payload_data.keys()) if carbone_payload_data else []}")

    return carbone_payload_data


def get_report_details_from_schedule(schedule: ReportSchedule):
    """
    Converts a ReportSchedule instance to a format expected by the carbone generator.
    Example:
        [
            {
                "name": "AllDevice_EH",
                "formats": "pdf,html"
            }
        ]
    """
    logger.info(f"Converting ReportSchedule to carbone format: schedule_id={schedule.id}")
    logger.debug(f"Schedule details: report_type={schedule.report_type}, report_name={schedule.report_name}")

    file_types = ",".join(schedule.file_types)
    logger.debug(f"Joined file types: {file_types}")

    column_headers = schedule.column_headers
    filter_customer_type = schedule.filter_customer_type
    logger.debug(f"Retrieved column_headers: {column_headers}, filter_customer_type: {filter_customer_type}")

    result = [
        {
            "name": schedule.report_type,
            "formats": file_types,
            "column_headers": column_headers,
            "filter_customer_type": filter_customer_type,
            "actual_report_name": schedule.report_name,
        }
    ]

    logger.info(
        f"Successfully converted ReportSchedule to carbone format: name={schedule.report_type}, formats={file_types}")
    logger.debug(f"Complete result structure: {result}")

    return result


def get_template_carbone_id(report_type, file_type, tenant_ids):
    logger.info(f"Searching for template: report_type={report_type}, file_type={file_type}")
    logger.debug(f"Tenant IDs for search: {tenant_ids}")

    # Treat htmlInline as regular HTML for template selection
    original_file_type = file_type
    file_type = "html" if file_type.lower() == "htmlinline" else file_type.lower()
    if original_file_type != file_type:
        logger.debug(f"Converted file_type from {original_file_type} to {file_type}")

    template_file_type = "docx" if file_type == "pdf" else file_type
    if template_file_type != file_type:
        logger.debug(f"Using template_file_type: {template_file_type} for file_type: {file_type}")

    # Try tenant-specific template
    logger.info(f"Searching for tenant-specific template with type: {template_file_type}")
    template = (
        ReportTemplate.objects.filter(
            report_type=report_type,
            templateFileType=template_file_type,
            tenant_id__in=tenant_ids,
        )
        .order_by("-created_at")
        .first()
    )

    if template:
        logger.info(f"Found tenant-specific template: carbone_id={template.carbone_id}, tenant_id={template.tenant_id}")
    else:
        logger.info("No tenant-specific template found, searching for global template")

        # Fallback to global template if no tenant-specific one is found
        template = (
            ReportTemplate.objects.filter(
                report_type=report_type,
                templateFileType=template_file_type,
                is_global=True,
            )
            .order_by("-created_at")
            .first()
        )

        if template:
            logger.info(f"Found global template: carbone_id={template.carbone_id}")
        else:
            logger.error(
                f"No template found for report_type={report_type}, file_type={file_type}, template_file_type={template_file_type}")

    if template:
        logger.info(f"Successfully retrieved template carbone_id: {template.carbone_id}")
        return template.carbone_id
    else:
        error_message = f"No template found for report: {report_type}, format: {file_type}"
        logger.error(f"Template search failed: {error_message}")
        raise ValueError(error_message)


@api_view(["POST"])
def triggerCarboneReportNow(request, schedule_id):
    logger.info(f"API request to trigger Carbone report: schedule_id={schedule_id}")
    logger.debug(f"Request method: {request.method}, user: {getattr(request.user, 'username', 'anonymous')}")

    result = trigger_carbone_report(schedule_id)

    logger.info(f"API request completed for schedule_id={schedule_id}, status={result.status_code}")
    return result


def trigger_carbone_report(schedule_id):
    logger.info(f"Starting Carbone report generation for schedule_id={schedule_id}")

    try:
        logger.info("Retrieving ReportSchedule from database")
        schedule = ReportSchedule.objects.get(id=schedule_id)
        logger.info(f"Found schedule: report_type={schedule.report_type}, tenant_names={schedule.tenant_names}")

        emailTo = schedule.email_to
        logger.debug(f"Email recipients: {emailTo}")

        logger.info("Getting report details from schedule")
        reportDetails = get_report_details_from_schedule(schedule)
        logger.info(f"Retrieved {len(reportDetails)} report details")

        allReports = []

        for detail in reportDetails:
            logger.info(f"Processing report detail: {detail.get('name', 'unknown')}")
            try:
                report_name = detail.get("name")
                report_type = detail.get("report_type")
                filter_customer_type = detail.get("filter_customer_type")
                report_formats = detail["formats"].split(",")  # "html,pdf,xlsx"
                actual_report_name = detail.get("actual_report_name")

                logger.info(f"Report: {report_name}, formats: {report_formats}, customer_type: {filter_customer_type}")
                logger.debug(f"Report type: {report_type}, actual name: {actual_report_name}")

                for template_type in report_formats:
                    logger.info(f"Generating {report_name} in format: {template_type}")
                    try:
                        tenant_names = schedule.tenant_names
                        logger.debug(f"Using tenant_names: {tenant_names}")

                        logger.info(f"Getting Carbone template ID for {report_name}-{template_type}")
                        carbone_template_id = get_template_carbone_id(
                            report_type=report_name,
                            file_type=template_type.lower(),
                            tenant_ids=tenant_names,
                        )
                        logger.info(f"Retrieved template ID: {carbone_template_id}")

                        logger.info(f"Getting Carbone payload for {report_name}")
                        carbonePayloadData = getCarbonePayloadForReport(
                            template_type, report_name, schedule, filter_customer_type
                        )

                        logger.info(
                            f"Carbone Payload Data for {report_name}-{template_type}: {carbonePayloadData}"
                        )

                        logger.info(f"Calling Carbone report generation for {report_name}-{template_type}")
                        report = generateCarboneReportCelery(
                            template_type,
                            carbone_template_id,
                            carbonePayloadData,
                            report_name,
                        )
                        logger.info(f"Successfully generated report: {report_name}-{template_type}")

                        allReports.append(
                            {
                                "name": report_name,
                                "templateType": template_type,
                                "path": report["path"],
                                "content": report.get("content", b""),
                            }
                        )
                        logger.debug(f"Added report to collection: {report_name}-{template_type}")

                    except Exception as e:
                        logger.error(
                            f"Failed to generate {report_name} in {template_type}: {e}\n{traceback.format_exc()}"
                        )
                        continue  # Skip this format

            except Exception as e:
                logger.error(
                    f"Failed to process report detail: {detail}, error: {e}\n{traceback.format_exc()}"
                )
                continue

        logger.info(f"Generated {len(allReports)} reports total")

        if not allReports:
            logger.error("No reports were successfully generated")
            return HttpResponse(
                "No reports generated. Check logs for details.", status=500
            )

        logger.info("Starting file processing and S3 upload operations")
        attachments = {}
        file_content = ""
        report_paths = {}
        generated_formats = []

        for report in allReports:
            logger.info(f"Processing report for S3 upload: {report['name']}-{report['templateType']}")
            try:
                # Get filter_customer_type from the first element of reportDetails list
                customer_type = reportDetails[0].get("filter_customer_type", "all")
                customer_type_capitalized = (
                    customer_type.title() if customer_type != "ALL" else "all"
                )
                customer_suffix = (
                    "All Devices"
                    if customer_type == "ALL"
                    else customer_type_capitalized
                )
                template_extension = "html" if report["templateType"] == "htmlInline" else report["templateType"]
                filename = (
                    f"{report['name']}_{customer_suffix}.{template_extension}"
                )
                logger.debug(f"Generated filename: {filename}")

                template_type = report["templateType"]
                content = report["content"]
                logger.debug(f"Report content size: {len(content)} bytes")

                logger.info(f"Saving report {filename} to S3.")
                if (template_type == "htmlInline"):
                    saved_path = saveFileToS3(content, report["name"], 'html')
                    logger.debug(f"Saved htmlInline report as HTML: {saved_path}")
                saved_path = saveFileToS3(content, report["name"], template_type)
                report_paths[template_type] = saved_path
                logger.info(f"Successfully saved {filename} to S3: {saved_path}")

                generated_formats.append(template_type)
                if template_type != "htmlInline":
                    attachments[filename] = content
                    logger.debug(f"Added attachment: {filename}")

                if template_type == "html" or template_type == "htmlInline":
                    file_content = content.decode("utf-8")
                    logger.debug(f"Decoded HTML content for email: {len(file_content)} characters")

            except Exception as e:
                logger.error(
                    f"Error while saving report {report['name']}: {e}\n{traceback.format_exc()}"
                )
                continue

        logger.info(f"Prepared {len(attachments)} email attachments and {len(report_paths)} S3 paths")

        try:
            logger.info("Preparing email for report delivery")
            customer_name = get_customer_name_from_type(schedule.filter_customer_type)
            logger.debug(f"Customer name resolved: {customer_name}")

            report_category = reportDetails[0]["name"]
            report_type_names = {
                "EngineHours": "Engine Hours",
                "FuelLevel": "Fuel Level",
                "DailySystemStatus": "Daily System Status",
                "WeeklyEnergyUsage": "Weekly Energy Usage ",
                "DailyVehicleLocation": "Daily Vehicle Location ",
                "DailyAlarmStatus": "Daily Alarm Status ",
                "FuelConsumptionReport": "Fuel Consumption Report",
            }
            report_type_label = report_type_names.get(report_category, "Report")
            logger.debug(f"Report type label: {report_type_label}")

            if CONSTANTS.EMAIL_SUBJECT:
                dev_prefix = CONSTANTS.EMAIL_SUBJECT
            else:
                dev_prefix = ""
            logger.debug(f"Email prefix: {dev_prefix}")

            if filter_customer_type == "ALL":
                subject = f"{dev_prefix} e-Boost All Devices -{report_type_label}"
            else:
                subject = f"{dev_prefix} e-Boost {customer_name}-{report_type_label}"
            logger.info(f"Email subject: {subject}")

            cc = []

            gmail.username = CONSTANTS.EMAIL_ADDR
            gmail.password = CONSTANTS.EMAIL_PASS
            gmail.sender = formataddr((CONSTANTS.EMAIL_NAME, CONSTANTS.EMAIL_ADDR))
            logger.debug(f"Email configuration set: sender={gmail.sender}")

            # Add automated message to email content
            automated_message = "<p>This is an automated message from the e-Boost RealM monitoring system.</p>"
            if file_content:
                email_html = f"{automated_message}{file_content}"
                logger.debug("Using HTML content from report for email body")
            else:
                email_html = f"<p>Hello, please find the attached report.</p>{automated_message}"
                logger.debug("Using default HTML content for email body")

            logger.info(f"Sending email to {len(emailTo) if isinstance(emailTo, list) else 1} recipients")
            gmail.send(
                receivers=emailTo,
                subject=subject,
                text="Hello, please find the attached report.\n\nThis is an automated message from the e-Boost RealM monitoring system.",
                html=email_html,
                attachments=attachments,
                cc=cc,
                sender=gmail.sender,
            )
            logger.info("Email sent successfully")

        except Exception as e:
            logger.error(f"Failed to send email: {e}\n{traceback.format_exc()}")
            return HttpResponse(
                "Failed to send email. Check logs for details.", status=500
            )

        try:
            logger.info("Logging report generation to database")
            # Handle htmlInline format
            formats_for_description = generated_formats.copy()
            if "htmlInline" in formats_for_description:
                if "html" in formats_for_description:
                    formats_for_description.remove("htmlInline")
                else:
                    formats_for_description.remove("htmlInline")
                    formats_for_description.append("html")
            logger.debug(f"Formats for logging: {formats_for_description}")

            log_report_generation(
                report_schedule_id=schedule_id,
                description=f"Triggered report(s) in formats: {', '.join(formats_for_description)}",
                email_sent=True,
                formats=formats_for_description,
                report_paths=report_paths,
            )
            logger.info("Report generation logged to database successfully")

        except Exception as e:
            logger.error(
                f"Failed to log report generation: {e}\n{traceback.format_exc()}"
            )

        success_message = f"Email sent successfully to {emailTo} with report(s): {', '.join(generated_formats)}."
        logger.info(f"Report generation completed successfully: {success_message}")
        return HttpResponse(success_message, status=200)

    except ReportSchedule.DoesNotExist:
        logger.error(f"ReportSchedule not found for ID: {schedule_id}")
        return HttpResponse("Invalid schedule ID provided.", status=404)

    except Exception as e:
        logger.critical(
            f"Unhandled error in trigger_carbone_report: {e}\n{traceback.format_exc()}"
        )
        return HttpResponse(
            f"Internal server error.\n\n{traceback.format_exc()}",
            status=500,
            content_type="text/plain",
        )


def upload_template_to_carbone(file_obj):
    """
    Upload a template file to Carbone and return the carbone_id.
    """
    logger.info(f"Starting template upload to Carbone: filename={file_obj.name}")
    logger.debug(
        f"File details: content_type={file_obj.content_type}, size={file_obj.size if hasattr(file_obj, 'size') else 'unknown'}")

    try:
        files = {"template": (file_obj.name, file_obj, file_obj.content_type)}
        headers = {
            "Authorization": CONSTANTS.CARBONE_API_KEY,
            "carbone-version": "5",
        }
        logger.debug("Prepared Carbone API request headers and files")

        logger.info("Sending template upload request to Carbone API")
        response = requests.post(
            "https://api.carbone.io/template", headers=headers, files=files
        )
        logger.info(f"Carbone API response status: {response.status_code}")

        if response.status_code != 200:
            logger.error(f"Carbone API request failed: {response.status_code} - {response.text}")
            raise Exception(
                f"Carbone API error: {response.status_code} - {response.text}"
            )

        carbone_data = response.json().get("data")
        logger.info(f"Successfully uploaded template to Carbone: {carbone_data}")
        return carbone_data

    except Exception as e:
        logger.error(f"Failed to upload template to Carbone: {str(e)}")
        raise Exception(f"Failed to upload template to Carbone: {str(e)}")


@api_view(["POST"])
def create_carbone_template(request):
    logger.info("Starting Carbone template creation via API")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    try:
        file_obj = request.FILES.get("file")
        report_type = request.data.get("report_type")
        file_type = request.data.get("file_type")
        tenant_id = request.data.get("tenant_id", "")
        # created_by = request.user.username

        logger.info(f"Template parameters: report_type={report_type}, file_type={file_type}, tenant_id={tenant_id}")
        logger.debug(f"File object: {file_obj.name if file_obj else 'None'}")

        is_global = request.data.get("is_global", False)
        tenant_id = request.data.get("tenant_id") if not is_global else None
        logger.debug(f"Template scope: is_global={is_global}, final_tenant_id={tenant_id}")

        column_headers = request.data.get("column_headers")
        if isinstance(column_headers, str):
            logger.debug("Parsing column_headers from JSON string")
            column_headers = json.loads(column_headers)
        logger.debug(f"Column headers: {column_headers}")

        # Optional: raise error if both global and tenant_id are provided
        if is_global and tenant_id:
            logger.error("Template cannot be both global and tenant-specific")
            return Response(
                {"error": "Cannot be both global and tenant-specific."}, status=400
            )

        # 1. Upload to S3
        # s3_url = upload_file_to_s3(file_obj)
        logger.debug("Skipping S3 upload, using sample URL")
        s3_url = "sample url"

        # 2. Upload to Carbone using helper
        logger.info("Uploading template to Carbone")
        carbone_response = upload_template_to_carbone(
            file_obj
        )  # {'templateId': 'c8d8a657624813a9de0a1a1fcc0fd095ef3a53bd0959391d7395e66db6d5e612', 'templateExtension': 'docx'}
        logger.info(
            f"Carbone upload successful: templateId={carbone_response.get('templateId')}, extension={carbone_response.get('templateExtension')}")

        file_obj.seek(0)
        logger.debug("Reset file pointer to beginning")

        original_filename = file_obj.name
        file_path = f"templates/{original_filename}"
        logger.debug(f"Saving file to local storage: {file_path}")

        content_file = ContentFile(file_obj.read(), name=original_filename)
        saved_path = default_storage.save(file_path, content_file)
        logger.info(f"File saved to local storage: {saved_path}")

        # 3. Save to DB
        logger.info("Creating ReportTemplate database record")
        template_record = ReportTemplate.objects.create(
            report_type=report_type,
            templateFileType=carbone_response["templateExtension"],
            tenant_id=tenant_id,
            # created_by=created_by,
            file=saved_path,
            carbone_id=carbone_response["templateId"],
            is_global=is_global,
            column_headers=column_headers,
        )
        logger.info(f"ReportTemplate created successfully: id={template_record.id}")

        response_data = {
            "message": "Template created successfully",
            "carboneId": carbone_response["templateId"],
        }
        logger.info(f"Template creation completed: carboneId={carbone_response['templateId']}")
        return Response(response_data, status=201)

    except Exception as e:
        logger.error(f"Error in create_carbone_template: {e}")
        return Response({"error": str(e)}, status=500)


@api_view(["GET"])
def list_carbone_templates(request):
    logger.info("Starting Carbone templates listing API")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    # Mappings from choices
    REPORT_TYPE_LABELS = dict(ReportTemplate.REPORT_TYPE_CHOICES)
    FILE_TYPE_LABELS = dict(ReportTemplate.FILE_TYPE_CHOICES)
    logger.debug(f"Loaded choice mappings: {len(REPORT_TYPE_LABELS)} report types, {len(FILE_TYPE_LABELS)} file types")

    # Fetch all ReportTemplate objects
    logger.info("Fetching all ReportTemplate objects from database")
    templates = ReportTemplate.objects.all().values(
        "id",
        "report_type",
        "templateFileType",
        "is_global",
        "tenant_id",
        "created_at",
        "column_headers",
    )
    logger.info(f"Retrieved {len(templates)} templates from database")

    logger.info("Starting template grouping by report_type")
    grouped_templates = {}
    for template in templates:
        report_type = template["report_type"]
        template_file_type = template.get("templateFileType", "Unknown")
        logger.debug(
            f"Processing template: id={template['id']}, report_type={report_type}, file_type={template_file_type}")

        if report_type not in grouped_templates:
            logger.debug(f"Creating new group for report_type: {report_type}")
            grouped_templates[report_type] = {
                "id": template["id"],
                "report_type": report_type,
                "report_type_label": REPORT_TYPE_LABELS.get(report_type, report_type),
                "is_global": template["is_global"],
                "tenant_id": template["tenant_id"],
                "created_at": template["created_at"],
                "templateFileTypes": [template_file_type],
                "templateFileTypeLabels": [
                    FILE_TYPE_LABELS.get(template_file_type, template_file_type)
                ],
                "column_headers": (
                    template["column_headers"] if template_file_type == "html" else None
                ),
            }
        else:
            logger.debug(f"Adding file type to existing group: {report_type}")
            grouped_templates[report_type]["templateFileTypes"].append(
                template_file_type
            )
            grouped_templates[report_type]["templateFileTypeLabels"].append(
                FILE_TYPE_LABELS.get(template_file_type, template_file_type)
            )
            if (
                    not grouped_templates[report_type]["column_headers"]
                    and template_file_type == "html"
            ):
                grouped_templates[report_type]["column_headers"] = template[
                    "column_headers"
                ]
                logger.debug(f"Updated column_headers for HTML template in {report_type}")

    logger.info(f"Template grouping completed: {len(grouped_templates)} unique report types")
    response_data = list(grouped_templates.values())
    logger.info(f"Returning {len(response_data)} grouped templates")
    return JsonResponse(response_data, safe=False)


@api_view(["GET"])
def fetch_report_schedules(request: Request):
    logger.info("Starting report schedules fetch API")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    recurrence = request.query_params.get("recurrence")
    tenant = request.query_params.get("tenant")
    created_by_customer = request.query_params.get("created_by_customer")
    is_periodic = request.query_params.get("is_periodic")  # << ADD this

    logger.info(
        f"Query parameters: recurrence={recurrence}, tenant={tenant}, created_by_customer={created_by_customer}, is_periodic={is_periodic}")

    filters = {}

    # Always exclude archived schedules
    filters["is_archived"] = False
    logger.debug("Applied default filter: is_archived=False")

    if recurrence:
        filters["recurrence"] = recurrence
        logger.debug(f"Applied recurrence filter: {recurrence}")
    if created_by_customer:
        filters["created_by_customer"] = created_by_customer
        logger.debug(f"Applied created_by_customer filter: {created_by_customer}")
    if tenant:
        filters["tenant_names__contains"] = [tenant]
        logger.debug(f"Applied tenant filter: {tenant}")
    if is_periodic is not None:
        # Convert "true"/"false" string to actual boolean
        if is_periodic.lower() == "true":
            filters["is_periodic"] = True
            logger.debug("Applied is_periodic filter: True")
        elif is_periodic.lower() == "false":
            filters["is_periodic"] = False
            logger.debug("Applied is_periodic filter: False")

    logger.info(f"Final filters applied: {filters}")
    logger.info("Querying ReportSchedule objects from database")
    report_schedules = ReportSchedule.objects.filter(**filters).order_by("-created_at")
    logger.info(f"Retrieved {len(report_schedules)} report schedules")

    logger.info("Starting schedule data processing with cron calculations")
    schedules_data = []

    for report in report_schedules:
        logger.debug(f"Processing schedule: id={report.id}, report_type={report.report_type}")

        logger.debug(f"Looking up PeriodicTask for schedule {report.id}")
        periodic_task = PeriodicTask.objects.filter(
            name=f"report-schedule-{report.id}"
        ).first()

        crontab_id = "N/A"
        next_run_time = "N/A"

        if periodic_task and periodic_task.crontab:
            logger.debug(f"Found periodic task for schedule {report.id}")
            crontab = periodic_task.crontab
            cron_expression = f"{crontab.minute} {crontab.hour} {crontab.day_of_month} {crontab.month_of_year} {crontab.day_of_week}"
            logger.debug(f"Cron expression: {cron_expression}")

            base_time = datetime.now(timezone.utc)
            cron_iter = croniter(cron_expression, base_time)
            next_run = cron_iter.get_next(datetime)
            logger.debug(f"Calculated next run time: {next_run}")

            tz = pytz.timezone(report.timezone)
            if next_run.tzinfo is None:
                next_run = tz.localize(next_run)
            else:
                next_run = next_run.astimezone(tz)

            next_run_time = next_run.strftime("%Y-%m-%d")
            crontab_id = crontab.id
            logger.debug(f"Final next run time: {next_run_time}, crontab_id: {crontab_id}")
        else:
            logger.debug(f"No periodic task found for schedule {report.id}")

        schedules_data.append(
            {
                "id": report.id,
                "report_type": report.report_type,
                "report_type_label": report.get_report_type_display(),
                "report_name": report.report_name,
                "file_types": report.file_types,
                "recurrence": report.recurrence,
                "column_headers": report.column_headers,
                "created_by_customer": report.created_by_customer,
                "filter_customer_type": report.filter_customer_type,
                "timezone": report.timezone,
                "hour": report.hour,
                "next_run_time": next_run_time,
                "email_to": report.email_to,
                "is_active": report.is_active,
                "created_at": report.created_at,
                "updated_at": report.updated_at,
                "crontab_id": crontab_id,
                "task_name": periodic_task.name if periodic_task else "N/A",
                "tenant": report.tenant_names,
                "appliedFor": "sampletenant",
            }
        )
        logger.debug(f"Added schedule {report.id} to response data")

    logger.info(f"Schedule data processing completed: {len(schedules_data)} schedules processed")
    logger.info("Returning report schedules response")
    return Response(schedules_data, status=status.HTTP_200_OK)


@api_view(["PATCH"])
def update_report_schedule_status(request, schedule_id):
    logger.info(f"Starting report schedule status update: schedule_id={schedule_id}")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    try:
        # Fetch the report schedule by ID
        logger.info(f"Fetching ReportSchedule from database: id={schedule_id}")
        # report_schedule = ReportSchedule.objects.get(id=id)
        report_schedule = ReportSchedule.objects.get(id=schedule_id)
        logger.info(
            f"Found ReportSchedule: report_type={report_schedule.report_type}, current_is_active={report_schedule.is_active}")

        # Update the 'is_active' field in the ReportSchedule
        is_active = request.data.get("is_active", report_schedule.is_active)
        logger.info(f"Updating is_active from {report_schedule.is_active} to {is_active}")

        report_schedule.is_active = is_active
        report_schedule.save()
        logger.info(f"ReportSchedule status updated successfully: id={schedule_id}")

        # Fetch the associated periodic task
        logger.info(f"Looking up associated PeriodicTask for schedule {schedule_id}")
        periodic_task = PeriodicTask.objects.filter(
            name=f"report-schedule-{id}"
        ).first()

        # If periodic task exists, update the 'enabled' field
        if periodic_task:
            logger.info(f"Found PeriodicTask: name={periodic_task.name}, current_enabled={periodic_task.enabled}")
            # Update the 'enabled' field in PeriodicTask to reflect 'is_active' in ReportSchedule
            periodic_task.enabled = is_active
            periodic_task.save()
            logger.info(f"PeriodicTask enabled status updated to {is_active}")
        else:
            logger.warning(f"No PeriodicTask found for schedule {schedule_id}")

        logger.info("Serializing updated ReportSchedule for response")
        serializer = ReportScheduleSerializer(report_schedule)
        logger.info(f"Report schedule status update completed successfully: schedule_id={schedule_id}")

        return Response(
            {
                "message": "Status updated and Periodic Task enabled flag updated",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )
    except ReportSchedule.DoesNotExist:
        logger.error(f"ReportSchedule not found: schedule_id={schedule_id}")
        return Response(
            {"message": "ReportSchedule not found"}, status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        logger.error(f"Error updating report schedule status: {e}")
        return Response({"message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


def sync_report_schedule_task(
        schedule_id: int,
        hour: str,
        recurrence: str,
        is_active: bool,
        is_periodic: bool = True,
        task_name_prefix: str = "report-schedule",
        task_path: str = "crudops.tasks.execute_report_schedule",
):
    logger.info(f"Starting Celery task synchronization: schedule_id={schedule_id}")
    logger.debug(f"Parameters: hour={hour}, recurrence={recurrence}, is_active={is_active}, is_periodic={is_periodic}")
    logger.debug(f"Task config: prefix={task_name_prefix}, path={task_path}")

    try:
        # Fetch the ReportSchedule instance to get the timezone
        logger.info(f"Fetching ReportSchedule for timezone: schedule_id={schedule_id}")
        schedule = ReportSchedule.objects.get(id=schedule_id)
        timezone_str = schedule.timezone
        logger.info(f"Retrieved timezone: {timezone_str}")

    except ReportSchedule.DoesNotExist:
        logger.warning(f"ReportSchedule not found, using default timezone: schedule_id={schedule_id}")
        timezone_str = "America/Chicago"  # Fallback to default if schedule not found

    """
    Create or update a django-celery-beat PeriodicTask for a ReportSchedule.
    """
    if not is_periodic:
        logger.info("Skipping periodic task creation - report is not periodic")
        # It's a one-time report, no periodic task needed
        return

    logger.info("Building cron configuration for periodic task")
    cron_kwargs = {
        "minute": "0",
        "hour": str(hour) if hour and hour != "*" else "*",
        "day_of_month": "*",
        "month_of_year": "*",
        "day_of_week": "*",
        "timezone": timezone_str,
    }
    logger.debug(f"Base cron config: {cron_kwargs}")

    if recurrence == "daily":
        logger.info("Configuring daily recurrence")
        # every day at given hour
        pass

    elif recurrence == "weekly":
        logger.info("Configuring weekly recurrence (Sundays)")
        # every Sunday (last day of week)
        cron_kwargs["day_of_week"] = "0"  # Sunday in cron

    elif recurrence == "monthly":
        logger.info("Configuring monthly recurrence (1st of month)")
        cron_kwargs["day_of_month"] = "1"

    elif recurrence == "yearly":
        logger.info("Configuring yearly recurrence (December 31st)")
        cron_kwargs["day_of_month"] = "31"
        cron_kwargs["month_of_year"] = "12"

    logger.info(f"Final cron configuration: {cron_kwargs}")

    # Create or get crontab
    logger.info("Creating or retrieving CrontabSchedule")
    crontab, created = CrontabSchedule.objects.get_or_create(**cron_kwargs)
    logger.info(f"CrontabSchedule {'created' if created else 'retrieved'}: id={crontab.id}")

    name = f"{task_name_prefix}-{schedule_id}"
    defaults = {
        "crontab": crontab,
        "task": task_path,
        "args": json.dumps([schedule_id]),
        "enabled": is_active,
    }
    logger.debug(f"PeriodicTask configuration: name={name}, defaults={defaults}")

    logger.info(f"Creating or updating PeriodicTask: {name}")
    pt, created = PeriodicTask.objects.update_or_create(name=name, defaults=defaults)
    logger.info(f"PeriodicTask {'created' if created else 'updated'}: name={pt.name}, enabled={pt.enabled}")

    return pt


def saveFileToS3(carbone_file_content, report_name, template_type):
    logger.info(f"Starting S3 file save: report_name={report_name}, template_type={template_type}")
    logger.debug(f"Content size: {len(carbone_file_content)} bytes")

    try:
        original_template_type = template_type
        if (template_type == "htmlInline"):
            template_type = "html"
            logger.debug(f"Converted template_type from {original_template_type} to {template_type}")

        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        unique_filename = f"{report_name}_{timestamp}.{template_type}"
        logger.info(f"Generated unique filename: {unique_filename}")

        logger.info("Creating ContentFile for storage")
        content_file = ContentFile(carbone_file_content)

        logger.info(f"Saving file to default storage: {unique_filename}")
        saved_path = default_storage.save(unique_filename, content_file)
        logger.info(f"File saved successfully to S3: {saved_path}")

        return saved_path
    except Exception as e:
        logger.error(f"Failed to save file to S3: report_name={report_name}, error={e}")
        return None


def getFileFromS3(filePath):
    logger.info(f"Starting S3 file retrieval: filePath={filePath}")

    try:
        # Check if the file exists in storage
        logger.info(f"Checking if file exists in S3: {filePath}")
        fileExist = default_storage.exists(filePath)
        logger.debug(f"File existence check result: {fileExist}")

        if not fileExist:
            logger.warning(f"File not found in S3: {filePath}")
            return None

        # Open the file from storage (S3 in this case)
        logger.info(f"Opening file from S3 storage: {filePath}")
        with default_storage.open(filePath, "rb") as file:
            file_content = file.read()
            logger.info(f"Successfully read file from S3: {len(file_content)} bytes")

        # Return the file content as bytes
        logger.info(f"File retrieval completed successfully: {filePath}")
        return file_content

    except Exception as e:
        logger.error(f"Failed to retrieve file from S3: filePath={filePath}, error={e}")
        return None


def deleteFileFromS3(filePath):
    """
    Delete a file from S3 storage.

    """
    logger.info(f"Starting S3 file deletion: filePath={filePath}")

    try:
        # Check if the file exists in storage
        logger.info(f"Checking if file exists before deletion: {filePath}")
        if default_storage.exists(filePath):
            logger.info(f"File exists, proceeding with deletion: {filePath}")
            default_storage.delete(filePath)
            logger.info(f"File deleted successfully from S3: {filePath}")
        else:
            logger.warning(f"File not found for deletion: {filePath}")

        return True
    except Exception as e:
        logger.error(f"Error deleting file {filePath} from S3: {str(e)}")
        return False


@api_view(["GET"])
def download_carbone_report_now(request):
    logger.info("Starting Carbone report download API")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    try:
        report_schedule_id = request.query_params.get("report_schedule_id")
        file_type = request.query_params.get("file_type", "html").lower()
        logger.info(f"Download parameters: report_schedule_id={report_schedule_id}, file_type={file_type}")

        if not report_schedule_id:
            logger.error("Missing required parameter: report_schedule_id")
            return Response({"error": "report_schedule_id is required."}, status=400)

        logger.info(f"Looking up ReportSchedule: id={report_schedule_id}")
        schedule = ReportSchedule.objects.filter(id=report_schedule_id).first()
        if not schedule:
            logger.error(f"ReportSchedule not found: id={report_schedule_id}")
            return Response({"error": "Invalid report_schedule_id."}, status=404)

        logger.info(
            f"Found schedule: report_type={schedule.report_type}, filter_customer_type={schedule.filter_customer_type}")
        report_type = schedule.report_type
        filter_customer_type = schedule.filter_customer_type

        if not report_type:
            logger.error(f"Missing report_type in schedule: id={report_schedule_id}")
            return Response(
                {"error": "report_type is required in schedule."}, status=400
            )

        # Step 1: Generate payload
        logger.info(f"Generating Carbone payload for report: {report_type}")
        template_type = file_type
        carbonePayloadData = getCarbonePayloadForReport(
            template_type, report_type, schedule, filter_customer_type
        )

        # raise Http404("The requested page was not found.")
        if not carbonePayloadData:
            logger.error(f"Failed to generate payload for report: {report_type}")
            return Response({"error": "Failed to generate payload."}, status=400)

        logger.info("Carbone payload generated successfully")

        # Step 2: Get the template ID
        tenant_ids = ["tenant1"]  # Can be dynamic later
        logger.info(f"Getting template ID for report_type={report_type}, file_type={file_type}")
        logger.debug(f"Using tenant_ids: {tenant_ids}")

        try:
            carbone_template_id = get_template_carbone_id(
                report_type=report_type, file_type=file_type, tenant_ids=tenant_ids
            )
            logger.info(f"Retrieved Carbone template ID: {carbone_template_id}")
        except ValueError as e:
            logger.error(f"No template found for report_type={report_type}, file_type={file_type}: {e}")
            return Response(
                {"error": "No matching Carbone template found."}, status=404
            )

        # Step 3: Generate report using Carbone API
        logger.info(f"Generating Carbone report: {report_type}-{file_type}")
        # report = generateCarboneReport(file_type, carbone_template_id, carbonePayloadData)
        report = generateCarboneReportCelery(
            file_type, carbone_template_id, carbonePayloadData, report_type
        )

        if not report or "content" not in report:
            logger.error(f"Failed to generate report content for {report_type}")
            return Response({"error": "Failed to generate report."}, status=500)

        logger.info(f"Report generated successfully: content_size={len(report['content'])} bytes")

        # Step 4: Optionally log report generation
        file_content = report["content"]
        # Use 'html' extension for htmlInline
        extension = "html" if file_type == "htmlInline" else file_type
        filename = f"{report_type}.{extension}"
        storage_path = f"reports/{filename}"
        logger.debug(f"Generated filename: {filename}, storage_path: {storage_path}")

        # Step 4: Save to storage
        logger.info(f"Saving report to S3: {report_type}")
        # Use the same extension for S3 storage
        saved_path = saveFileToS3(file_content, report_type, report["templateType"])
        logger.info(f"Report saved to S3: {saved_path}")

        # if file_type == "htmlinline":
        #     with open(saved_path, "r") as f:
        #         file_content = f.read()
        #     log_report_generation(
        #         report_schedule_id=report_schedule_id,
        #         description=f"Generated {report_type} report in htmlinline format.",
        #         email_sent=False,
        #         formats=["htmlinline"],
        #         report_paths={"htmlinline": saved_path},
        #     )
        #     return Response({"fileContent": file_content, "fileType": "htmlinline"})

        logger.info("Logging report generation to database")
        log_report_generation(
            report_schedule_id=report_schedule_id,
            description=f"Generated {report_type} report in {file_type.upper()} format.",
            email_sent=False,
            formats=[file_type],
            report_paths={file_type: saved_path},
        )
        logger.info("Report generation logged successfully")

        # Step 5: Return as file download
        file_content = report["content"]
        logger.info(f"Preparing file download response: filename={filename}")

        response = HttpResponse(file_content, content_type="application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'

        logger.info(
            f"Report download completed successfully: {report_type}-{file_type}, size={len(file_content)} bytes")
        return response

    except Exception as e:
        logger.error(f"Error in download_carbone_report_now: {e}")
        return Response({"error": "Internal server error"}, status=500)


@api_view(['PATCH'])
def archive_report_schedule(request, schedule_id):
    """
    Archive a report schedule by ID.
    Sets is_archived to True and is_active to False for the specified report schedule.
    """
    logger.info(f"Starting report schedule archival: schedule_id={schedule_id}")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    try:
        # Get the schedule or return 404 if not found
        logger.info(f"Retrieving ReportSchedule from database: id={schedule_id}")
        schedule = ReportSchedule.objects.get(id=schedule_id)
        logger.info(
            f"Found schedule: report_type={schedule.report_type}, current_is_active={schedule.is_active}, current_is_archived={getattr(schedule, 'is_archived', False)}")

        # Update the 'is_archived' and 'is_active' fields
        logger.info("Updating schedule status: setting is_archived=True, is_active=False")
        schedule.is_archived = True
        schedule.is_active = False
        schedule.save()
        logger.info(f"Schedule archived successfully: id={schedule_id}")

        # If this is a periodic task, disable the associated periodic task
        if getattr(schedule, 'is_periodic', False) == True:
            logger.info(f"Schedule is periodic, disabling associated PeriodicTask")
            task_name = f"report-schedule-{schedule.id}"
            logger.debug(f"Looking for PeriodicTask: name={task_name}")

            periodic_task = PeriodicTask.objects.filter(name=task_name).first()

            if periodic_task:
                logger.info(f"Found PeriodicTask: name={periodic_task.name}, disabling it")
                periodic_task.enabled = False
                periodic_task.save()
                logger.info("PeriodicTask disabled successfully")
            else:
                logger.warning(f"No PeriodicTask found for schedule: {task_name}")
        else:
            logger.debug("Schedule is not periodic, skipping PeriodicTask operations")

        logger.info("Serializing archived schedule for response")
        serializer = ReportScheduleSerializer(schedule)
        logger.info(f"Report schedule archival completed successfully: schedule_id={schedule_id}")

        return Response(
            {
                "message": "Report schedule archived successfully",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    except ReportSchedule.DoesNotExist:
        logger.error(f"ReportSchedule not found for archival: schedule_id={schedule_id}")
        return Response(
            {"error": "Report schedule not found"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        logger.error(f"Error archiving report schedule {schedule_id}: {str(e)}")
        return Response(
            {"error": "An error occurred while archiving the report schedule"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['DELETE'])
def delete_report_schedule(request, schedule_id):
    """
    Delete a report schedule by ID.
    """
    logger.info(f"Starting report schedule deletion: schedule_id={schedule_id}")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    try:
        # Get the schedule or return 404 if not found
        logger.info(f"Retrieving ReportSchedule from database: id={schedule_id}")
        schedule = ReportSchedule.objects.get(id=schedule_id)
        logger.info(
            f"Found schedule for deletion: report_type={schedule.report_type}, is_periodic={getattr(schedule, 'is_periodic', False)}")

        # Get the periodic task and crontab if this is a periodic task
        if getattr(schedule, 'is_periodic', False) == True:
            logger.info("Schedule is periodic, cleaning up associated PeriodicTask and CrontabSchedule")

            # Find and delete the periodic task
            task_name = f"report-schedule-{schedule.id}"
            logger.info(f"Looking for PeriodicTask to delete: name={task_name}")
            periodic_task = PeriodicTask.objects.filter(name=task_name).first()

            if periodic_task:
                logger.info(f"Found PeriodicTask: name={periodic_task.name}")
                # Store the crontab ID before deleting the task
                crontab_id = periodic_task.crontab_id
                logger.debug(f"Associated crontab_id: {crontab_id}")

                # Delete the periodic task
                periodic_task.delete()
                logger.info(f"PeriodicTask deleted: {task_name}")

                # If there's an associated crontab, check if it's used by other tasks
                if crontab_id:
                    logger.info(f"Checking if crontab {crontab_id} can be safely deleted")
                    crontab = CrontabSchedule.objects.filter(id=crontab_id).first()
                    if crontab and not PeriodicTask.objects.filter(crontab=crontab).exists():
                        # Only delete the crontab if no other tasks are using it
                        crontab.delete()
                        logger.info(f"CrontabSchedule deleted: id={crontab_id}")
                    else:
                        logger.info(f"CrontabSchedule retained (still in use by other tasks): id={crontab_id}")
            else:
                logger.warning(f"No PeriodicTask found for deletion: {task_name}")
        else:
            logger.debug("Schedule is not periodic, skipping PeriodicTask cleanup")

        # Delete all related report logs and their associated S3 files
        logger.info(f"Cleaning up ReportLog entries and S3 files for schedule {schedule_id}")
        report_logs = ReportLog.objects.filter(report_schedule=schedule)
        log_count = report_logs.count()
        logger.info(f"Found {log_count} ReportLog entries to delete")

        deleted_files_count = 0
        for log in report_logs:
            logger.debug(f"Processing ReportLog: id={log.id}")
            # Delete all files in report_paths if they exist
            if hasattr(log, 'report_paths') and isinstance(log.report_paths, dict):
                logger.debug(f"Found report_paths with {len(log.report_paths)} files")
                for file_type, file_path in log.report_paths.items():
                    if file_path:  # Only try to delete if path exists
                        logger.debug(f"Deleting S3 file: {file_path}")
                        success = deleteFileFromS3(file_path)
                        if success:
                            deleted_files_count += 1
                            logger.debug(f"Successfully deleted S3 file: {file_path}")
                        else:
                            logger.warning(f"Failed to delete S3 file: {file_path}")

        logger.info(f"Deleted {deleted_files_count} S3 files from ReportLog entries")

        # Now delete all the log entries
        report_logs.delete()
        logger.info(f"Deleted {log_count} ReportLog entries")

        # Finally, delete the schedule
        logger.info(f"Deleting ReportSchedule: id={schedule_id}")
        schedule.delete()
        logger.info(f"ReportSchedule deletion completed successfully: schedule_id={schedule_id}")

        return Response(
            {"message": "Report schedule and all related logs deleted successfully"},
            status=status.HTTP_204_NO_CONTENT
        )

    except ReportSchedule.DoesNotExist:
        logger.error(f"ReportSchedule not found for deletion: schedule_id={schedule_id}")
        return Response(
            {"error": "Report schedule not found"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        logger.error(f"Error deleting report schedule {schedule_id}: {str(e)}")
        return Response(
            {"error": "An error occurred while deleting the report schedule"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["GET"])
def downloadReportFromLog(request):
    logger.info("Starting report download from log API")
    logger.debug(f"Request user: {getattr(request.user, 'username', 'anonymous')}")

    report_log_id = request.query_params.get("report_log_id")
    file_type = request.query_params.get("file_type", "pdf")  # Default to 'pdf'
    logger.info(f"Download parameters: report_log_id={report_log_id}, file_type={file_type}")

    # Get the report log based on the report_schedule_id
    logger.info(f"Retrieving ReportLog from database: id={report_log_id}")
    report_log = ReportLog.objects.filter(id=report_log_id).first()

    if not report_log:
        logger.error(f"ReportLog not found: id={report_log_id}")
        return Response({"error": "Report not found."}, status=404)

    logger.info(
        f"Found ReportLog: id={report_log.id}, schedule_id={report_log.report_schedule_id if hasattr(report_log, 'report_schedule_id') else 'unknown'}")

    report_paths = report_log.report_paths
    logger.debug(f"Available report paths: {list(report_paths.keys()) if report_paths else 'None'}")

    if file_type not in report_paths:
        logger.error(
            f"Requested file_type not available: {file_type}, available types: {list(report_paths.keys()) if report_paths else 'None'}")
        return Response({"error": "File type not available."}, status=400)

    file_path = report_paths[file_type]
    logger.info(f"Resolved file path for {file_type}: {file_path}")

    # Fetch the file content from S3
    logger.info(f"Retrieving file content from S3: {file_path}")
    file_content = getFileFromS3(file_path)

    if not file_content:
        logger.error(f"Failed to retrieve file content from S3: {file_path}")
        return Response({"error": "File could not be retrieved from S3."}, status=500)

    logger.info(f"Successfully retrieved file content from S3: size={len(file_content)} bytes")

    # Return the base64-encoded file content
    logger.info("Encoding file content to base64 for response")
    file_content_base64 = base64.b64encode(file_content).decode("utf-8")
    logger.info(f"File download from log completed successfully: report_log_id={report_log_id}, file_type={file_type}")

    return Response({"fileContent": file_content_base64, "fileType": file_type})

