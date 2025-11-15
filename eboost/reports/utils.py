# # ---------------- Standard Library ----------------
# import os
# import json
# import traceback
# import logging
# from datetime import datetime, timezone
# from collections import defaultdict
# import base64
#
# # ---------------- Third-Party Libraries ----------------
# import requests
# import pytz
# from loguru import logger
# from croniter import croniter
# from redmail import gmail
#
# # ---------------- Django Core ----------------
# from django.conf import settings
# from django.http import JsonResponse, HttpResponse
# from django.test import RequestFactory
# from django.utils.timezone import now
# from django.db.models import Q, Max
#
# # ---------------- Django REST Framework ----------------
# from rest_framework import viewsets, status, generics
# from rest_framework.response import Response
# from rest_framework.decorators import api_view
# from rest_framework.request import Request
# from micro_apis.views import site_location_report
# from micro_apis.views import fuel_consumption_report, transform_to_simple_array
#
# # ---------------- Django Tenants ----------------
# from django_tenants.utils import schema_context
#
# # ---------------- Django Celery Beat ----------------
# from django_celery_beat.models import CrontabSchedule, PeriodicTask
#
# # ---------------- Project-Specific ----------------
# import CONSTANTS
# from tenant.models import Tenant
# from client.models import Sites, DataTable
# from sharedapp.models import ReportSchedule, ReportTemplate, ReportLog
# from micro_apis.serializers import BasicSiteSerializer
# from utils.functions import convert_django_objs_to_dict, handle_customer_notfound
# from .serializers import ReportScheduleSerializer, ReportLogSerializer
# from tenant.models import Tenant
#
# # ---------------- Runtime Objects ----------------
# factory = RequestFactory()
#
# from django.db.models import Q
# from django.db.models import Max
# from utils.functions import convert_django_objs_to_dict
# from utils.functions import handle_customer_notfound
# import dateutil.parser as dt
# from datetime import datetime, timedelta, time
# from django.db.models.functions import Abs
# from client.serializers import DataTableSerializer
# from django.db.models import F
# from django.core.files.storage import default_storage
# from django.core.files.base import ContentFile
# from bs4 import BeautifulSoup
# import io
# import zipfile
# from openpyxl import load_workbook
# from openpyxl.styles import Font
# import xml.etree.ElementTree as ET
# import requests
# from django.http import HttpResponse
# from xhtml2pdf import pisa
# from io import BytesIO
# from email.utils import formataddr
# import pytz
#
# utc = pytz.utc
# pst = pytz.timezone("US/Pacific")
#
#
#
#
# def datatable_report(target_value_name=["Engine Hours"], customer="ALL"):
#     """Returns live_bp_values of all sites/equipments under a customer"""
#     current_utc_time = now()  # Use Django's timezone-aware `now()`
#     response_data = []
#     combined_data = []
#
#     # if 'customer' is passsed, that schema will be opened, else ALL
#     if customer == "ALL":
#         tenants = Tenant.objects.all()
#     else:
#         tenants = [customer]  # must be an array even if single str
#
#     for tenant in tenants:
#         if isinstance(tenant, Tenant):
#             schema_name = tenant.schema_name
#         else:
#             schema_name = tenant  # customer as arguement
#         with schema_context(schema_name):
#             try:
#                 # Get all sites associated with the customer
#                 sites_queryset = Sites.objects.all()
#                 sites = list(sites_queryset.values_list("id", flat=True))
#             except Exception as e:
#                 return ({"detail": f"Error fetching sites: {str(e)}"},)
#             site_serializer = BasicSiteSerializer(sites_queryset, many=True)
#             site_details_map = {site["id"]: site for site in site_serializer.data}
#             # Initialize response with site details for all sites
#             response_data = [
#                 {
#                     "site_id": site_id,
#                     "site_details": site_details_map.get(site_id, {}),
#                     "equipment_data": [],
#                 }
#                 for site_id in sites
#             ]
#
#             # Fetch latest timestamps for all equipment across filtered sites
#             try:
#                 latest_data = (
#                     DataTable.objects.filter(
#                         site_id__in=sites, equipment_id__isnull=False
#                     )
#                     .values("site_id", "equipment_id")
#                     .annotate(latest_value_datetime=Max("value_datetime"))
#                 )
#             except Exception as e:
#                 return ({"detail": f"Error fetching latest data: {str(e)}"},)
#             # If there's no data in DataTable, return the response with just site details
#             if not latest_data:
#                 # return Response(response_data, status=status.HTTP_200_OK)
#                 continue
#
#             # Build a Q object to filter all data matching the latest timestamps
#             filters = Q()
#             for item in latest_data:
#                 filters |= Q(
#                     site_id=item["site_id"],
#                     equipment_id=item["equipment_id"],
#                     value_datetime=item["latest_value_datetime"],
#                     value_name__in=target_value_name,
#                 )
#
#             # Fetch all data matching the filters in one query
#             try:
#                 all_data = DataTable.objects.filter(filters)
#             except Exception as e:
#                 return {"detail": f"Error fetching data: {str(e)}"}
#
#             # Create a map of site_id to response object for easier updating
#             response_map = {item["site_id"]: item for item in response_data}
#
#             # Organize data into the response structure
#             for entry in all_data:
#                 site_id = entry.site_id
#                 equipment_id = entry.equipment_id
#                 value_datetime = entry.value_datetime
#
#                 if not value_datetime:
#                     continue
#
#                 time_difference = current_utc_time - value_datetime
#                 live_flag = (
#                     "live"
#                     if time_difference.total_seconds() < 45 * 60
#                     else "last-known-data"
#                 )
#
#                 # Find the existing equipment data or create new
#                 equipment_data = response_map[site_id]["equipment_data"]
#                 equipment_entry = next(
#                     (
#                         item
#                         for item in equipment_data
#                         if item["equipment_id"] == equipment_id
#                     ),
#                     None,
#                 )
#
#                 if not equipment_entry:
#                     equipment_entry = {
#                         "equipment_id": equipment_id,
#                         "LiveStatus": live_flag,
#                         "data": [],
#                     }
#                     equipment_data.append(equipment_entry)
#
#                 equipment_entry["data"].append(
#                     {
#                         "value_name": entry.value_name,
#                         "value": entry.value,
#                         "value_datetime": entry.value_datetime,
#                         "source_id": entry.source_id,
#                         "equipment_name": entry.equipment_name,
#                         "equipment_id": entry.equipment_id,
#                         "site": entry.site_id,
#                     }
#                 )
#
#                 # combined_data.append({schema_name: equipment_entry})
#             # If we need reponse under customer name, use below reponse
#             combined_data.append({schema_name: response_data})
#     result = combined_data
#     return convert_django_objs_to_dict(result)
#
#
#
# # PostProcessing Carbone Html
# def convert_history_urls_to_links(html_content):
#     soup = BeautifulSoup(html_content, "html.parser")
#     rows = soup.find_all("tr")
#
#     for row in rows:
#         cells = row.find_all("td")
#         if not cells:
#             continue  # skip non-data rows
#
#         history_cell = cells[-1]
#         url_text = history_cell.get_text(strip=True)
#
#         if url_text == "--" or not url_text.strip():
#             continue
#
#         if url_text.startswith("http://") or url_text.startswith("https://"):
#             link_tag = soup.new_tag("a", href=url_text, target="_blank")
#             link_tag.string = "View History"
#             history_cell.clear()
#             history_cell.append(link_tag)
#
#     return str(soup)
# #post processing excel-carbone report-adding hyperlinks to history column
# def convert_excel_history_to_hyperlinks(excel_content):
#     """
#     Convert URLs in excel to hyperlinks, starting from row 9
#     """
#     try:
#         # First, fix the missing sharedStrings.xml if needed
#         excel_file = io.BytesIO(excel_content)
#
#         with zipfile.ZipFile(excel_file, 'r') as original_zip:
#             file_list = original_zip.namelist()
#             if 'xl/sharedStrings.xml' not in file_list:
#                 fixed_excel = io.BytesIO()
#                 with zipfile.ZipFile(fixed_excel, 'w', zipfile.ZIP_DEFLATED) as new_zip:
#                     # Copy all files
#                     for item in file_list:
#                         data = original_zip.read(item)
#                         new_zip.writestr(item, data)
#
#                     # Add minimal sharedStrings.xml
#                     shared_strings = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
# <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"/>'''
#                     new_zip.writestr('xl/sharedStrings.xml', shared_strings)
#
#                 fixed_excel.seek(0)
#                 excel_content = fixed_excel.getvalue()
#
#         # Now use openpyxl
#         excel_file = io.BytesIO(excel_content)
#         workbook = load_workbook(excel_file)
#         worksheet = workbook.active
#
#         # Define hyperlink style
#         hyperlink_font = Font(color="0000FF", underline="single")
#
#         urls_converted = 0
#
#         # Process rows starting from row 9
#         for row_num in range(9, worksheet.max_row + 1):
#             # Check from 3rd column onwards for URLs
#             for col_num in range(3, worksheet.max_column + 1):
#                 cell = worksheet.cell(row=row_num, column=col_num)
#
#                 if cell.value:
#                     cell_value = str(cell.value).strip()
#
#                     # Check if it's a URL (but not an image URL)
#                     if (cell_value.startswith(('http://', 'https://')) and
#                         'image' not in cell_value.lower() and
#                         cell_value != '--'):
#
#
#                         # Convert to hyperlink
#                         cell.value = "View History"
#                         cell.hyperlink = cell_value
#                         cell.font = hyperlink_font
#
#                         urls_converted += 1
#
#                         # Break after finding first URL in this row (optional)
#                         break
#
#
#         # Save the modified workbook
#         output_excel = io.BytesIO()
#         workbook.save(output_excel)
#         output_excel.seek(0)
#
#         result = output_excel.getvalue()
#
#         return result
#
#     except Exception as e:
#         import traceback
#
#         return excel_content
# #post processing html-carbone report-converting html to pdf
# def convert_html_to_pdf(html_bytes):
#     try:
#         pdf_output = BytesIO()
#         result = pisa.CreatePDF(src=html_bytes.decode("utf-8"), dest=pdf_output)
#         if result.err:
#             raise Exception("❌ Failed to convert HTML to PDF")
#         return pdf_output.getvalue()
#     except Exception as e:
#         raise
#
# def generateCarboneReportCelery(
#     template_type, carbone_template_id, carbonePayloadData, report_name
# ):
#     try:
#         is_html_to_pdf = False
#         if template_type == "pdf" and report_name == "DailyVehicleLocation":
#             template_type = "html"
#             template_id = CONSTANTS.HTMLTOPDF_CARBONEID
#             is_html_to_pdf = True
#         else:
#             template_id = carbone_template_id
#
#         generate_url = f"{CONSTANTS.CARBONE_API_URL}render/{template_id}"
#         apiheaders = {
#             "Authorization": f"Bearer {CONSTANTS.CARBONE_API_KEY}",
#             "Content-Type": "application/json",
#             "Accept": "application/json",
#             "carbone-version": "5",
#         }
#         # Extract the 'data' dictionary from the payload
#         carbone_data = carbonePayloadData.get("data", {}).copy()
#         carbone_data["custom_logo"] = carbonePayloadData.get("custom_logo")
#         carbone_data["pioneer_logo"] = carbonePayloadData.get("pioneer_logo")
#         carbone_data["reportDateTime"] = carbonePayloadData.get("reportDateTime")
#         carbone_data["title"] = carbonePayloadData.get("report_title")
#         carbone_data["end_date"] = carbonePayloadData.get("end_date")
#         carbone_data["start_date"] = carbonePayloadData.get("start_date")
#
#         if (
#             (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "DailyAlarmStatus"
#             )
#             or (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "DailySystemStatus"
#             )
#             or (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "DailyVehicleLocation"
#             )
#             or (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "FuelLevel"
#             )
#             or (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "EngineHours"
#             )
#             or (
#                 (template_type == "html" or template_type == "htmlInline")
#                 and report_name == "WeeklyEnergyUsage"
#             )
#         ):
#             input_data = carbonePayloadData
#             error_fields = {
#                 "Common Alarm",
#                 "Battery Charge Alarm",
#                 "Warning Alarm",
#                 "Shutdown Alarm",
#                 "System Not Ready",
#                 "Emergency Stop",
#                 "High Engine Temp",
#                 "Low Coolant Temp",
#                 "Not in Auto",
#                 "Over Crank",
#                 "Over Speed",
#             }
#             warning_fields = {
#                 "High Battery Volts",
#                 "Low Battery Volts",
#                 "Low Coolant Level",
#                 "Oil Pressure Low",
#                 "Pre High Engine Temp",
#                 "Pre Low Oil Pressure",
#             }
#
#             # Get original headers - exclude first header (Device) for DailySystemStatus and DailyAlarmStatus
#             if report_name in ["DailySystemStatus", "DailyAlarmStatus"]:
#                 original_headers = input_data["data"]["headers"][1:]
#             else:
#                 original_headers = input_data["data"]["headers"]
#
#             # Construct headers list with types
#             headers = []
#             errorCount = 0
#             warningCount = 0
#             if report_name == "DailyAlarmStatus":
#                 for name in original_headers:
#                     if name in error_fields:
#                         headers.append({"name": name, "type": "error"})
#                         errorCount += 1
#                     elif name in warning_fields:
#                         headers.append({"name": name, "type": "warning"})
#                         warningCount += 1
#
#             elif report_name in [
#                 "DailySystemStatus",
#                 "FuelLevel",
#                 "EngineHours",
#                 "DailyVehicleLocation",
#                 "WeeklyEnergyUsage",
#             ]:
#                 for name in original_headers:
#                     headers.append({"name": name})
#
#             # Flatten the sample data
#
#             try:
#                 reports = input_data.get("data", {}).get("reports", [])
#
#                 # Handle WeeklyEnergyUsage format differently
#                 if report_name == "WeeklyEnergyUsage":
#                     # For WeeklyEnergyUsage, we need to flatten the multi-date structure
#                     device_data = {}
#
#                     # Group data by device name
#                     for report in reports:
#                         date = report.get("date")
#                         samples = report.get("sample", [])
#
#                         for sample in samples:
#                             sample_data = sample.get("data", [])
#                             if (
#                                 len(sample_data) >= 4
#                             ):  # Device, Date, Fuel Level, Engine Hours
#                                 device_name = sample_data[0]
#                                 received_date = sample_data[1]
#                                 fuel_level = sample_data[2]
#                                 engine_hours = sample_data[3]
#
#                                 # Create a unique key for each device-date combination
#                                 key = f"{device_name}_{received_date}"
#
#                                 if key not in device_data:
#                                     device_data[key] = {
#                                         "device": device_name,
#                                         "received_date": received_date,
#                                         "fuel_level": fuel_level,
#                                         "engine_hours": engine_hours,
#                                     }
#
#                     # Convert to the expected format
#                     data = []
#                     for key, device_info in device_data.items():
#                         data.append(
#                             {
#                                 "values": [
#                                     {"value": device_info["device"]},
#                                     {"value": device_info["received_date"]},
#                                     {"value": device_info["fuel_level"]},
#                                     {"value": device_info["engine_hours"]},
#                                 ]
#                             }
#                         )
#
#                 else:
#                     # Handle other report types (FuelLevel, EngineHours, etc.)
#                     if reports:
#                         samples = reports[0].get("sample", [])
#
#                         data = [
#                             {
#                                 "values": [
#                                     {"value": val} for val in sample.get("data", [])
#                                 ]
#                             }
#                             for sample in samples
#                         ]
#                     else:
#                         samples = []
#                         data = []
#
#             except (IndexError, TypeError) as e:
#
#                 samples = []
#                 data = []
#
#             # Final transformed output
#             output = {
#                 "custom_logo": input_data["custom_logo"],
#                 "pioneer_logo": input_data["pioneer_logo"],
#                 "report_title": input_data["report_title"],
#                 "reportDateTime": input_data["reportDateTime"],
#                 "errorCount": errorCount,
#                 "warningCount": warningCount,
#                 "headers": headers,
#                 "data": data,
#             }
#
#             # Add start and end dates for WeeklyEnergyUsage report
#             if report_name == "WeeklyEnergyUsage":
#                 output["startDate"] = input_data.get("start_date", "")
#                 output["endDate"] = input_data.get("end_date", "")
#
#             carbone_data = output
#
#         # Conditionally remove 'date' from each report entry if criteria are met
#         if (
#             template_type == "html" or template_type == "htmlInline"
#         ) and report_name == "AllDevice_EH":
#             reports = carbone_data.get("reports", [])
#
#             for report in reports:
#                 values = report.get("values", {})
#
#         # Convert htmlInline to html for Carbone API compatibility
#         convert_to_type = "html" if template_type == "htmlInline" else template_type
#
#         carbone_payload = {
#             "template": {"excel": {"mergeCells": True, "mergeOn": "date"}},
#             "convertTo": convert_to_type,
#             "data": carbone_data,
#         }
#
#
#         # raise ValueError("No renderId received from Carbone API.")
#
#         response = requests.post(generate_url, json=carbone_payload, headers=apiheaders)
#         if response.status_code != 200:
#
#             raise ValueError(f"Report generation failed. Response: {response.text}")
#
#         render_id = response.json().get("data", {}).get("renderId")
#         if not render_id:
#             raise ValueError("No renderId received from Carbone API.")
#
#         # Download the report
#         report_url = f"{CONSTANTS.CARBONE_API_URL}render/{render_id}"
#         report_response = requests.get(report_url, headers=apiheaders)
#         if report_response.status_code != 200:
#
#             raise ValueError(
#                 f"Failed to download report. Response: {report_response.text}"
#             )
#
#         report_content = report_response.content
#         if (template_type == "html"or template_type == "htmlInline") and report_name == "DailyVehicleLocation":
#
#             modified_html = convert_history_urls_to_links(
#                 report_content.decode("utf-8")
#             )
#             report_content = modified_html.encode("utf-8")
#         if is_html_to_pdf:
#
#             report_content = convert_html_to_pdf(report_content)
#             template_type = "pdf"
#
#         elif template_type == "xlsx" and report_name == "DailyVehicleLocation":
#             report_content = convert_excel_history_to_hyperlinks(report_content)
#
#         return {"path": "", "content": report_content, "templateType": template_type}
#
#     except Exception as e:
#
#         raise  # Let the caller handle the error
#
#
# def get_report_title_and_logo(filter_customer_type, report_name):
#
#     # default_logo = "https://s3-eboost.s3.ap-south-1.amazonaws.com/image.png"
#     default_logo = "https://s3-eboost.s3.ap-south-1.amazonaws.com/image+(3)+(1).png"
#     customer_profile = Tenant.objects.get(schema_name="pioneer")
#     pioneer_logo = customer_profile.customer_logo
#
#     report_type_names = {
#         "EngineHours": "Engine Hours",
#         "FuelLevel": "Fuel Level",
#         "DailySystemStatus": "Daily System Status",
#         "WeeklyEnergyUsage": "Weekly Energy Usage ",
#         "DailyVehicleLocation": "Daily Vehicle Location ",
#         "DailyAlarmStatus": "Daily Alarm Status ",
#         "FuelConsumptionReport": "Fuel Consumption Report",
#     }
#
#     # Get friendly report type name
#     report_type_label = report_type_names.get(report_name, "Report")
#
#     if filter_customer_type == "ALL":
#
#         title = f"e-Boost All Devices {report_type_label} Report"
#         return title, default_logo, pioneer_logo
#
#     try:
#         customer_profile = Tenant.objects.get(schema_name=filter_customer_type)
#         customer_name = customer_profile.name
#         if (customer_name=="BC Hydro" and report_name=="DailyVehicleLocation"):
#           logo_url="https://s3-eboost.s3.ap-south-1.amazonaws.com/logo-bchydro.png"
#         else:
#           logo_url = customer_profile.customer_logo or default_logo
#
#         title = f"e-Boost {customer_name} {report_type_label} Report"
#         if customer_profile.customer_logo:
#             return title, logo_url, default_logo
#         else:
#             return title, logo_url, pioneer_logo
#
#     except Tenant.DoesNotExist:
#         title = f"Customer {report_type_label} Report"
#         return title, default_logo
#
#
# def structure_weekly_payload(
#     data,
#     custom_logo=None,
#     schedule=None,
#     template_type=None,
#     pioneer_logo=None,
#     report_name="None",
#     titletext="None",
#     filter_customer_type="None",
# ):
#
#     column_headers = getattr(schedule, "column_headers", [])
#     allowed_keys = [
#         col["headerValue"]
#         for col in column_headers
#         if "headerValue" in col and col["headerValue"].lower() != "date"
#     ]
#     header_labels = [
#         col["headerText"]
#         for col in column_headers
#         if "headerText" in col and col["headerText"].lower() != "date"
#     ]
#     current_date = now().strftime("%m-%d-%Y")
#     reports = []
#
#     # STEP 1: Organize data by site + date
#     site_date_map = defaultdict(
#         lambda: {
#             "fuel_level": None,
#             "engine_hours": defaultdict(str),
#             "site_name": "",
#             "site_id": None,
#             "customer": "",
#         }
#     )
#
#     for customer_dict in data:
#         for customer, sites in customer_dict.items():
#             for site in sites:
#                 site_id = site.get("site_id")
#                 site_name = site.get("site_details", {}).get("name", "")
#                 equipment_list = site.get("equipment_data", [])
#
#                 for equipment in equipment_list:
#                     for entry in equipment.get("data", []):
#                         dt = entry.get("value_datetime")
#                         if not dt:
#                             continue
#                         date_key = dt[:10]  # just the date part
#
#                         row_key = (customer, site_name, date_key)
#                         row = site_date_map[row_key]
#                         row["site_name"] = site_name
#                         row["site_id"] = site_id
#                         row["customer"] = customer
#
#                         if entry["value_name"] == "Fuel Level":
#                             row["fuel_level"] = entry.get("value", "")
#                         elif entry["value_name"] == "Engine Hours":
#                             eq_name = entry.get("equipment_name", "--")
#                             val = entry.get("value", "--")
#                             row["engine_hours"][eq_name] = val
#
#     # STEP 2: Flatten into report format
#     for (customer, site_name, date), values in sorted(site_date_map.items()):
#         customer_profile = get_customer_name_from_type(customer)
#         if filter_customer_type == "ALL":
#             device_name = f"{customer_profile} {site_name}"
#         else:
#             device_name = f"{site_name}"
#         engine_str = ", ".join(
#             f"{eq_name}: {val}"
#             for eq_name, val in sorted(values["engine_hours"].items())
#         )
#
#         row_dict = {
#             "date": date,
#             "received_date": date,
#             "device": device_name,
#             # "fuel_level": max(0.0, values.get("Fuel Level", 0.0)),
#             # "fuel_level": 0.0 if values.get("Fuel Level") == -1.0 else "",
#             "fuel_level": (
#                 0.0
#                 if values.get("fuel_level") == -1.0
#                 else values.get("fuel_level", "--")
#             ),
#             "engine_hours": engine_str,
#             "site_name": site_name,
#             "site_id": values["site_id"],
#             "unit": site_name,
#             "customer": customer,
#         }
#
#         # Apply allowed_keys filtering
#         filtered_row = {
#             k: v for k, v in row_dict.items() if not allowed_keys or k in allowed_keys
#         }
#         row_data = [
#             filtered_row.get(k, "") for k in allowed_keys if k.lower() != "date"
#         ]
#
#         reports.append({"date": date, "sample": [{"data": row_data}]})
#
#     report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
#     return {
#         "custom_logo": custom_logo,
#         "pioneer_logo": pioneer_logo,
#         "report_title": titletext,
#         "reportDateTime": report_time,
#         "data": {
#             "reportDateTime": report_time,
#             "headers": header_labels,
#             "reports": reports,
#         },
#     }
#
#
#
# def convert_negative_values(value):
#     """Convert -1 or -99 values to 0 if numeric, or 'N/A' if string/other"""
#
#     if isinstance(value, (int, float)):
#         if value in [-1, -99]:
#             return 0
#         if value=='N/A':
#             return '--'
#         return value
#
#     return '--'
#
# def convert_negative_and_handle_percentage(value):
#     """Convert -1 or -99 values to 0 if numeric, or 'N/A' if string/other. For percentage values, return '?' if value is >100 or <-99."""
#     if isinstance(value, (int, float)):
#         if value in [-1, -99]:
#             return 0
#         if value > 100 or value < -99:  # Handle percentage values
#             return '?'
#         if value=='N/A':
#             return '--'
#         return value
#     return '--'
#
# def format_decimal(value, decimal_places=2):
#     """Format a numeric value to have exactly decimal_places decimal places"""
#     if isinstance(value, (int, float)):
#         if value == 0:
#             return "0"
#         if value=='N/A':
#             return '--'
#
#         return f"{value:.{decimal_places}f}"
#     return value
#
# def convert_to_na_if_negative(value):
#     """Convert -1 or -99 values to 'N/A'"""
#     if value == -1 or value == -99:
#         return "--"
#     return value
#
#
# def structure_FuelConsumption_payload(
#     data,
#     custom_logo=None,
#     schedule=None,
#     template_type=None,
#     pioneer_logo=None,
#     report_name="FuelConsumptionReport",
#     titletext="None",
#     filter_customer_type=None,
# ):
#
#     # Build final payload
#     return data
#
#
# def structure_payload(
#     data,
#     custom_logo=None,
#     schedule=None,
#     template_type=None,
#     pioneer_logo=None,
#     report_name="None",
#     titletext="None",
#     filter_customer_type=None,
# ):
#     """Process equipment data and format it into a structured report payload."""
#     # Extract column configuration from schedule
#     column_headers = getattr(schedule, "column_headers", [])
#     allowed_keys = [
#         col["headerValue"]
#         for col in column_headers
#         if "headerValue" in col and col["headerValue"].lower() != "date"
#     ]
#     header_labels = [
#         col["headerText"]
#         for col in column_headers
#         if "headerText" in col and col["headerText"].lower() != "date"
#     ]
#
#     # Initialize report collections
#     all_reports = []
#     current_date = now().strftime("%m-%d-%Y")
#
#     # Process each customer's data
#     for customer_dict in data:
#         if not isinstance(customer_dict, dict):
#             continue
#
#         for customer, sites in customer_dict.items():
#             if not isinstance(sites, list):
#                 continue
#
#             # Process each site
#             for site in sites:
#                 site_info = extract_site_info(site)
#                 equipment_list = site.get("equipment_data", [])
#
#                 if not equipment_list:
#                     # Create empty report for sites without equipment
#                     empty_report = create_empty_report(
#                         customer, site_info, allowed_keys, current_date, report_name
#                     )
#                     all_reports.append(empty_report)
#                     continue
#                 # Process each equipment
#                 add_bch_fuel_to_gen01(customer, equipment_list, report_name)
#
#                 for equipment in equipment_list:
#                     # Skip bchydro equipment without BCH-Fuel source
#                     if should_skip_equipment(customer, equipment, report_name):
#                         continue
#
#                     # Extract equipment data
#                     equipment_data = process_equipment_data(equipment)
#
#                     # Create device names
#                     device_names = create_device_names(
#                         customer,
#                         site_info,
#                         equipment_data,
#                         report_name,
#                         filter_customer_type,
#                     )
#
#                     # Build final report
#                     report = build_equipment_report(
#                         customer,
#                         site_info,
#                         equipment_data,
#                         device_names,
#                         allowed_keys,
#                         current_date,
#                         report_name,
#                     )
#                     all_reports.append(report)
#
#     # Handle DailyAlarmStatus report type
#     if report_name == "DailyAlarmStatus":
#         all_reports = process_daily_alarm_status(all_reports)
#
#     sorted_reports = sorted(
#             all_reports, key=lambda x: x["values"].get("device", "")
#         )
#     grouped_reports = group_reports_by_date(sorted_reports, allowed_keys)
#
#     # Build final payload
#     return build_final_payload(
#         custom_logo, pioneer_logo, titletext, header_labels, grouped_reports
#     )
#
# def process_daily_alarm_status(all_reports):
#     """
#     Process daily alarm status reports to filter out entries without any 'ON' values.
#
#     Args:
#         all_reports: List of report dictionaries
#
#     Returns:
#         List of filtered reports that have at least one 'ON' value
#     """
#     filtered_reports = []
#
#     for report in all_reports:
#         values = report.get("values", {})
#
#         # Check if any value (except 'device' and 'date') is 'ON'
#         has_on_value = False
#         for key, value in values.items():
#             if key not in ['device', 'date'] and value == 'ON':
#                 has_on_value = True
#                 break
#
#         if has_on_value:
#             filtered_reports.append(report)
#
#     return filtered_reports
#
# def extract_site_info(site):
#     """Extract site information from site data."""
#     site_details = site.get("site_details", {})
#     bp_siteinfo = (
#         site_details.get("bp_siteinfo", {})
#         if isinstance(site_details.get("bp_siteinfo"), dict)
#         else {}
#     )
#
#     return {
#         "site_id": site.get("site_id"),
#         "site_name": site_details.get("name", ""),
#         "bp_siteinfo_name": bp_siteinfo.get("sitename", ""),
#     }
#
#
# def should_skip_equipment(customer, equipment, report_name):
#     """Check if equipment should be skipped for bchydro fuel level reports."""
#     if customer.lower() == "bchydro":
#         # Skip EV chargers for any report
#         has_ev_charger = any(
#             entry.get("equipment_name") in ["EV_Charger", "EV Charger"]
#             for entry in equipment.get("data", [])
#         )
#         if has_ev_charger:
#             return True
#
#         # Skip if no BCH-Fuel source (only for FuelLevel report)
#         if report_name == "FuelLevel":
#             has_bch_fuel = any(
#                 entry.get("source_id") == "BCH-Fuel"
#                 for entry in equipment.get("data", [])
#             )
#             return not has_bch_fuel
#
#         # For WeeklyEnergyUsage and DailySystemStatus
#         if report_name in ["WeeklyEnergyUsage", "DailySystemStatus"]:
#             # Check if equipment has BCH-Fuel entries
#             has_bch_fuel = any(
#                 entry.get("source_id") == "BCH-Fuel"
#                 for entry in equipment.get("data", [])
#             )
#
#             if has_bch_fuel:
#                 # Skip BCH-Fuel equipment (will be handled separately)
#                 return True
#
#             # Don't skip non-BCH-Fuel equipment
#             return False
#
#     return False
#
# def add_bch_fuel_to_gen01(customer, equipment_list, report_name):
#     """Add BCH-Fuel data to existing Gen_01 equipment."""
#     if customer.lower() != "bchydro" or report_name not in ["WeeklyEnergyUsage", "DailySystemStatus"]:
#         return
#
#     # Collect BCH-Fuel data by site
#     bch_fuel_data_by_site = {}
#
#     for equipment in equipment_list:
#         has_bch_fuel = any(
#             entry.get("source_id") == "BCH-Fuel"
#             for entry in equipment.get("data", [])
#         )
#
#         if has_bch_fuel:
#             site = equipment.get("data", [{}])[0].get("site")  # Get site from first data entry
#             fuel_level_entries = [
#                 entry for entry in equipment.get("data", [])
#                 if (entry.get("source_id") == "BCH-Fuel" and
#                     entry.get("value_name") == "Fuel Level")
#             ]
#
#             if fuel_level_entries:
#                 if site not in bch_fuel_data_by_site:
#                     bch_fuel_data_by_site[site] = []
#
#                 # Transform entries for Gen_01
#                 for entry in fuel_level_entries:
#                     new_entry = entry.copy()
#                     new_entry["equipment_name"] = "Gen_01"
#                     new_entry["source_id"] = "bluepillar"
#                     new_entry["equipment_id"] = None  # Will be updated when added to Gen_01
#                     bch_fuel_data_by_site[site].append(new_entry)
#
#     # Add to existing Gen_01 equipment
#     for equipment in equipment_list:
#         # Check if this is Gen_01 by looking at the data entries
#         is_gen01 = any(
#             entry.get("equipment_name") == "Gen_01"
#             for entry in equipment.get("data", [])
#         )
#
#         if is_gen01:
#             site = equipment.get("data", [{}])[0].get("site")
#             if site in bch_fuel_data_by_site:
#                 # Update equipment_id to match Gen_01's equipment_id
#                 for entry in bch_fuel_data_by_site[site]:
#                     entry["equipment_id"] = equipment.get("equipment_id")
#
#                 # Add the transformed entries to Gen_01's data
#                 equipment["data"].extend(bch_fuel_data_by_site[site])
#
# def process_equipment_data(equipment):
#     """Extract and process data from equipment entries."""
#     equipment_data = {
#         "equipment_id": equipment.get("equipment_id"),
#         "equipment_name": "N/A",
#         "received_date": "N/A",
#         # Initialize all metrics
#         "engine_hours": "N/A",
#         "running": "N/A",
#         "fuel_level": "N/A",
#         "coolant_temp": "N/A",
#         "pv_gen_watt": "N/A",
#         "solar_battery_soc": "N/A",
#         "solar_battery_voltage": "N/A",
#         "generator_battery_voltage": "N/A",
#         "current_load_watt": "N/A",
#         "battery_state": "N/A",
#         "last_service_hours": "N/A",
#         "supplying_load": "N/A",
#         "current_location": "N/A",
#         "movement": "N/A",
#         # Initialize all alarms to N/A
#         "common_alarm": "N/A",
#         "battery_charge_alarm": "N/A",
#         "warning_alarm": "N/A",
#         "shutdown_alarm": "N/A",
#         "system_not_ready": "N/A",
#         "emergency_stop": "N/A",
#         "high_engine_temp": "N/A",
#         "low_coolant_temp": "N/A",
#         "not_in_auto": "N/A",
#         "overcrank": "N/A",
#         "overspeed": "N/A",
#         "high_battery_volts": "N/A",
#         "low_battery_volts": "N/A",
#         "low_coolant_level": "N/A",
#         "oil_pressure_low": "N/A",
#         "pre_high_engine_temp": "N/A",
#         "pre_low_oil_pressure": "N/A",
#     }
#
#     # Process each data entry
#     for entry in equipment.get("data", []):
#         raw_value = entry.get("value", "")
#         value_name = entry.get("value_name")
#
#         # Update metadata
#         if entry.get("value_datetime"):
#             equipment_data["received_date"] = entry["value_datetime"]
#         if entry.get("equipment_name"):
#             equipment_data["equipment_name"] = entry["equipment_name"]
#
#         # Process each value type
#         if value_name == "Engine Hours":
#             raw_value = convert_negative_values(raw_value)
#             # Ensure we always format to 2 decimal places
#             if isinstance(raw_value, (int, float)):
#                 equipment_data["engine_hours"] = format_decimal(raw_value)
#             else:
#                 equipment_data["engine_hours"] = raw_value
#         elif value_name == "Running":
#             equipment_data["running"] = convert_negative_values(raw_value)
#         elif value_name == "Fuel Level":
#             equipment_data["fuel_level"] = convert_negative_and_handle_percentage(raw_value)
#         elif value_name == "Coolant Temp":
#             equipment_data["coolant_temp"] = convert_negative_values(raw_value)
#         elif value_name == "Supplying Load":
#             equipment_data["supplying_load"] = convert_negative_values(raw_value)
#         elif value_name == "Battery Voltage":
#             equipment_data["generator_battery_voltage"] = convert_negative_values(
#                 raw_value
#             )
#         elif value_name == "Current Location":
#             equipment_data["current_location"] = convert_to_na_if_negative(raw_value)
#         elif value_name == "Movement":
#             equipment_data["movement"] = convert_to_na_if_negative(raw_value)
#         # Process alarm values
#         elif value_name in [
#             "Common Alarm",
#             "Battery Charge Alarm",
#             "Warning Alarm",
#             "Shutdown Alarm",
#             "System Not Ready",
#             "Emergency Stop",
#             "High engine Temp",
#             "Low Coolant Temp",
#             "Not in Auto",
#             "Over Crank",
#             "Over Speed",
#             "High Battery Volts",
#             "Low Battery Volts",
#             "Low Coolant Level",
#             "Oil Pressure Low",
#             "Pre High Engine Temp",
#             "Pre Low Oil Pressure",
#         ]:
#             alarm_key = convert_alarm_name_to_key(value_name)
#             equipment_data[alarm_key] = convert_negative_values(raw_value)
#
#     return equipment_data
#
#
# def convert_alarm_name_to_key(value_name):
#     """Convert alarm value_name to equipment_data key."""
#     alarm_mapping = {
#         "Common Alarm": "common_alarm",
#         "Battery Charge Alarm": "battery_charge_alarm",
#         "Warning Alarm": "warning_alarm",
#         "Shutdown Alarm": "shutdown_alarm",
#         "System Not Ready": "system_not_ready",
#         "Emergency Stop": "emergency_stop",
#         "High engine Temp": "high_engine_temp",
#         "Low Coolant Temp": "low_coolant_temp",
#         "Not in Auto": "not_in_auto",
#         "Over Crank": "overcrank",
#         "Over Speed": "overspeed",
#         "High Battery Volts": "high_battery_volts",
#         "Low Battery Volts": "low_battery_volts",
#         "Low Coolant Level": "low_coolant_level",
#         "Oil Pressure Low": "oil_pressure_low",
#         "Pre High Engine Temp": "pre_high_engine_temp",
#         "Pre Low Oil Pressure": "pre_low_oil_pressure",
#     }
#     return alarm_mapping.get(value_name, value_name.lower().replace(" ", "_"))
#
#
# # def create_device_names(customer, site_info, equipment_data, report_name):
# #     """Create device names based on customer and report type."""
# #     site_name = site_info["site_name"]
# #     equipment_name = equipment_data["equipment_name"]
#
#
# #     return {
# #         "device": (
# #             f"{customer} {site_name}"
# #             if report_name == "FuelLevel"
# #             else f"{customer} {site_name} {equipment_name}"
# #         ),
# #         "fuel_device_name": f"{customer} {site_name}",
# #         "bchydro_sitename": (
# #             f"{site_name} {equipment_name}"
# #             if customer.lower() == "bchydro"
# #             else site_name
# #         ),
# #     }
# def get_customer_name_from_type(filter_customer_type):
#     """Get customer name from Tenant model using filter_customer_type as schema_name."""
#     try:
#         customer_profile = Tenant.objects.get(schema_name=filter_customer_type)
#         return customer_profile.name
#     except Tenant.DoesNotExist:
#         return filter_customer_type  # Return the type itself if customer not found
#
#
# def create_device_names(
#     customer, site_info, equipment_data, report_name, filter_customer_type
# ):
#     """Create device names based on customer and report type."""
#     site_name = site_info["site_name"]
#     equipment_name = equipment_data["equipment_name"]
#     customer_name = get_customer_name_from_type(customer)
#     if filter_customer_type == "ALL":
#         return {
#             "device": (
#                 f"{customer_name} {site_name}"
#                 if report_name == "FuelLevel"
#                 else f"{customer_name} {site_name} {equipment_name}"
#             ),
#             "fuel_device_name": f"{customer_name} {site_name}",
#             "bchydro_sitename": (
#                 f"{site_name} {equipment_name}"
#                 if customer.lower() == "bchydro"
#                 else site_name
#             ),
#         }
#     else:
#         return {
#             "device": (
#                 f"{site_name}"
#                 if report_name == "FuelLevel"
#                 else f"{site_name} {equipment_name}"
#             ),
#             "fuel_device_name": f"{site_name}",
#             "bchydro_sitename": (
#                 f"{site_name} {equipment_name}"
#                 if customer.lower() == "bchydro"
#                 else site_name
#             ),
#         }
#
#
# def convert_binary_status(value):
#     """Convert 0/1 values to OFF/ON, preserve N/A, default to N/A."""
#     if value == 0 or value == 0.0:
#         return "OFF"
#     elif value == 1 or value == 1.0:
#         return "ON"
#     elif value == "N/A":
#         return "--"
#     else:
#         return "--"
#
#
# def convert_binary_without_NA(value):
#     """Convert 0/1 values to OFF/ON, preserve N/A, default to N/A."""
#     if value == 0 or value == 0.0:
#         return "OFF"
#     elif value == 1 or value == 1.0:
#         return "ON"
#     elif value == "N/A":
#         return ""
#     else:
#         return ""
#
#
# def process_fuel_level(fuel_level):
#
#     """Process fuel level with special negative value handling."""
#     if fuel_level != "" and fuel_level is not None:
#         try:
#             if float(fuel_level) < 0:
#                 return 0.0
#         except (ValueError, TypeError):
#             pass
#         if fuel_level in ["", None, "N/A"]:
#             level = '--'
#         else:
#             level = fuel_level
#
#     return level
#
# def convert_NA_to_dash(value):
#     if value in ["", None, "N/A"]:
#         return "--"
#     return value
#
#
# def build_equipment_report(
#     customer,
#     site_info,
#     equipment_data,
#     device_names,
#     allowed_keys,
#     current_date,
#     report_name,
# ):
#     """Build the final equipment report."""
#     report = {
#         "received_date": equipment_data["received_date"],
#         "customer": customer,
#         "device": device_names["device"],
#         "fuel_device_name": device_names["fuel_device_name"],
#         "engine_hours": convert_NA_to_dash(equipment_data["engine_hours"]),
#         "site_id": site_info["site_id"],
#         "site_name": site_info["site_name"],
#         "unit": site_info["site_name"],
#         "current_location": convert_NA_to_dash(equipment_data["current_location"]),
#         "movement": convert_NA_to_dash(equipment_data["movement"]),
#         "bchydroSitename": device_names["bchydro_sitename"],
#         "equipment_id": equipment_data["equipment_id"],
#         "running": convert_binary_status(equipment_data["running"]),
#         "bp_siteName": site_info["bp_siteinfo_name"],
#         "fuel_level": process_fuel_level(equipment_data["fuel_level"]),
#         "solar_battery_soc": equipment_data["solar_battery_soc"],
#         "solar_battery_voltage": equipment_data["solar_battery_voltage"],
#         "generator_battery_voltage": convert_NA_to_dash(equipment_data["generator_battery_voltage"]),
#         "current_load_watt": equipment_data["current_load_watt"],
#         "battery_state": equipment_data["battery_state"],
#         "pv_gen_watt": equipment_data["pv_gen_watt"],
#         "coolant_temp": convert_NA_to_dash(equipment_data["coolant_temp"]),
#         "last_service_hours": equipment_data["last_service_hours"],
#         "supplying_load": convert_binary_status(equipment_data["supplying_load"]),
#         # All alarm statuses
#         "common_alarm": convert_binary_without_NA(equipment_data["common_alarm"]),
#         "battery_charge_alarm": convert_binary_without_NA(
#             equipment_data["battery_charge_alarm"]
#         ),
#         "warning_alarm": convert_binary_without_NA(equipment_data["warning_alarm"]),
#         "shutdown_alarm": convert_binary_without_NA(equipment_data["shutdown_alarm"]),
#         "system_not_ready": convert_binary_without_NA(
#             equipment_data["system_not_ready"]
#         ),
#         "emergency_stop": convert_binary_without_NA(equipment_data["emergency_stop"]),
#         "high_engine_temp": convert_binary_without_NA(
#             equipment_data["high_engine_temp"]
#         ),
#         "low_coolant_temp": convert_binary_without_NA(
#             equipment_data["low_coolant_temp"]
#         ),
#         "not_in_auto": convert_binary_without_NA(equipment_data["not_in_auto"]),
#         "overcrank": convert_binary_without_NA(equipment_data["overcrank"]),
#         "overspeed": convert_binary_without_NA(equipment_data["overspeed"]),
#         "high_battery_volts": convert_binary_without_NA(
#             equipment_data["high_battery_volts"]
#         ),
#         "low_battery_volts": convert_binary_without_NA(
#             equipment_data["low_battery_volts"]
#         ),
#         "low_coolant_level": convert_binary_without_NA(
#             equipment_data["low_coolant_level"]
#         ),
#         "oil_pressure_low": convert_binary_without_NA(
#             equipment_data["oil_pressure_low"]
#         ),
#         "pre_high_engine_temp": convert_binary_without_NA(
#             equipment_data["pre_high_engine_temp"]
#         ),
#         "pre_low_oil_pressure": convert_binary_without_NA(
#             equipment_data["pre_low_oil_pressure"]
#         ),
#     }
#
#     # Filter by allowed keys and add date
#     filtered = {
#         k: v for k, v in report.items() if not allowed_keys or k in allowed_keys
#     }
#     if report_name != "WeeklyEnergyUsage":
#         filtered["date"] = current_date
#
#     return {"values": filtered}
#
#
# def create_empty_report(customer, site_info, allowed_keys, current_date, report_name):
#     """Create an empty report for sites without equipment."""
#     report = {
#         "customer": customer,
#         "fuel_device_name": f"{customer} {site_info['site_name']}",
#         "device": f"{customer} {site_info['site_name']}",
#         "engine_hours": "--",
#         "site_id": site_info["site_id"],
#         "site_name": site_info["site_name"],
#         "unit": site_info["site_name"],
#         "current_location": "--",
#         "movement": "--",
#         "bchydroSitename": site_info["site_name"],
#         "equipment_id": "",
#         "Running": "--",
#         "bp_siteName": site_info["bp_siteinfo_name"],
#         "fuel_level": "--",
#         "solar_battery_soc": "--",
#         "solar_battery_voltage": "--",
#         "generator_battery_voltage": "--",
#         "current_load_watt": "--",
#         "battery_state": "--",
#         "pv_gen_watt": "--",
#         "coolant_temp": "--",
#         "last_service_hours": "--",
#         "supplying_load": "--",
#         # All alarms default to N/A for empty reports
#         "common_alarm": "--",
#         "battery_charge_alarm": "--",
#         "warning_alarm": "--",
#         "shutdown_alarm": "--",
#         "system_not_ready": "--",
#         "emergency_stop": "--",
#         "high_engine_temp": "--",
#         "low_coolant_temp": "--",
#         "not_in_auto": "--",
#         "overcrank": "--",
#         "overspeed": "--",
#         "high_battery_volts": "--",
#         "low_battery_volts": "--",
#         "low_coolant_level": "--",
#         "oil_pressure_low": "--",
#         "pre_high_engine_temp": "--",
#         "pre_low_oil_pressure": "--",
#     }
#
#     filtered = {
#         k: v for k, v in report.items() if not allowed_keys or k in allowed_keys
#     }
#     if report_name != "WeeklyEnergyUsage":
#         filtered["date"] = current_date
#
#     return {"values": filtered}
#
#
# def group_reports_by_date(sorted_reports, allowed_keys):
#     """Group reports by date for final output."""
#     grouped = defaultdict(list)
#     for report in sorted_reports:
#         val_dict = report["values"]
#         date = val_dict.get("date")
#         row_data = [
#             val_dict.get(key, "") for key in allowed_keys if key.lower() != "date"
#         ]
#         grouped[date].append({"data": row_data})
#
#     return [{"date": date, "sample": samples} for date, samples in grouped.items()]
#
#
# def build_final_payload(custom_logo, pioneer_logo, titletext, header_labels, reports):
#     """Build the final payload structure."""
#     report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
#     return {
#         "custom_logo": custom_logo,
#         "pioneer_logo": pioneer_logo,
#         "report_title": titletext,
#         "reportDateTime": report_time,
#         "data": {
#             "reportDateTime": report_time,
#             "headers": header_labels,
#             "reports": reports,
#         },
#     }
# def convert_utc_to_pst(dt_str):
#     try:
#         dt_utc = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=utc)
#         return dt_utc.astimezone(pst).strftime("%Y-%m-%d %H:%M:%S")
#     except:
#         return dt_str
#
# def structure_location_payload(
#     data,
#     custom_logo=None,
#     schedule=None,
#     template_type=None,
#     pioneer_logo=None,
#     report_name="None",
#     titletext="None",
# ):
#     column_headers = getattr(schedule, "column_headers", []) if schedule else []
#
#     allowed_keys = [
#         col["headerValue"]
#         for col in column_headers
#         if "headerValue" in col and col["headerValue"].lower() != "date"
#     ]
#
#     header_labels = [
#         col["headerText"]
#         for col in column_headers
#         if "headerText" in col and col["headerText"].lower() != "date"
#     ]
#
#     current_date = now().strftime("%m-%d-%Y")
#     reports = []
#
#     for customer_dict in data:
#         if not isinstance(customer_dict, dict):
#             continue
#
#         for customer, sites in customer_dict.items():
#             for site in sites:
#
#                 site_id = site.get("site_id", "--")
#                 site_name = site.get("site_details", {}).get("name", "--")
#                 location_data = site.get("location_data", {})
#
#                 current_location = location_data.get("current_location", "--")
#                 previous_location = location_data.get("previous_location", "--")
#                 customer_profile = get_customer_name_from_type(customer)
#
#                 report = {
#                     "customer": customer_profile,
#                     "site_id": site_id,
#                     "site_name": site_name,
#                     "unit": site_name,
#                     "current_location": current_location,
#                     "previous_location": previous_location,
#                     "movement": location_data.get("movement", "--"),
#                     "start_date": convert_utc_to_pst(location_data.get("start_date", "--")),
#                     "end_date": convert_utc_to_pst(location_data.get("end_date", "--")),
#                     "history": location_data.get("history", "--"),
#                 }
#
#                 filtered = {
#                     k: v
#                     for k, v in report.items()
#                     if not allowed_keys or k in allowed_keys
#                 }
#
#                 if report_name != "WeeklyEnergyUsage":
#                     filtered["date"] = current_date
#
#                 reports.append({"values": filtered})
#
#     # Sorting and grouping
#     if report_name == "DailyVehicleLocation":
#         all_reports = sorted(
#             reports,
#             key=lambda x: (
#                 x["values"].get("customer", ""),
#                 x["values"].get("site_name", "")
#             )
#         )
#     else:
#         all_reports = sorted(reports, key=lambda x: x["values"].get("site_name", ""))
#     grouped = defaultdict(list)
#
#     for report in all_reports:
#         val_dict = report["values"]
#         date = val_dict.get("date")
#         row_data = [
#             val_dict.get(key, "") for key in allowed_keys if key.lower() != "date"
#         ]
#         grouped[date].append({"data": row_data})
#
#     formatted_reports = [
#         {"date": date, "sample": samples} for date, samples in grouped.items()
#     ]
#     report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
#
#     payload = {
#         "custom_logo": custom_logo,
#         "pioneer_logo": pioneer_logo,
#         "report_title": titletext,
#         "reportDateTime": report_time,
#         "data": {
#             "reportDateTime": report_time,
#             "headers": header_labels,
#             "reports": formatted_reports,
#         },
#     }
#
#     return payload
#
#
# def get_week_dates():
#     yesterday = datetime.today() - timedelta(days=1)
#     start_date = yesterday - timedelta(days=6)  # 7 days total, ending yesterday
#
#     return start_date.strftime("%Y-%m-%d"), yesterday.strftime("%Y-%m-%d")
#
#
# def get_payload_config(filter_customer_type, logo_url):
#     return {
#         "EngineHours": {
#             "logo": logo_url,
#             "value_names": ["Engine Hours"],
#             "customer": filter_customer_type,
#             "data_fn": datatable_report,
#         },
#         "FuelLevel": {
#             "logo": logo_url,
#             "value_names": ["Fuel Level"],
#             "customer": filter_customer_type,
#             "data_fn": datatable_report,
#         },
#         "DailySystemStatus": {
#             "logo": logo_url,
#             "value_names": [
#                 "Running",
#                 "Supplying Load",
#                 "Fuel Level",
#                 "Solar Battery(SOC)",
#                 "Solar Battery(Voltage)",
#                 "Generator Battery(Voltage)",
#                 "Current Load (Watt)",
#                 "Battery State",
#                 "PV Gen(Watt)",
#                 "Coolant Temp",
#                 "Engine Hours",
#                 "Last Service",
#                 "Battery Voltage",
#             ],
#             "customer": filter_customer_type,
#             "data_fn": datatable_report,
#         },
#         "WeeklyEnergyUsage": {
#             "logo": logo_url,
#             "value_names": ["Fuel Level", "Engine Hours"],
#             "customer": filter_customer_type,
#             "data_fn": WeeklyData,
#         },
#         "DailyVehicleLocation": {
#             "logo": logo_url,
#             "value_names": ["Current Location", "Movement"],
#             "value_names": ["Current Location", "Movement"],
#             "customer": filter_customer_type,
#             "data_fn": site_location_report,
#         },
#         "DailyAlarmStatus": {
#             "logo": logo_url,
#             "value_names": [
#                 "Common Alarm",
#                 "Battery Charge Alarm",
#                 "Warning Alarm",
#                 "Shutdown Alarm",
#                 "System Not Ready",
#                 "Emergency Stop",
#                 "High Engine Temp",
#                 "Low Coolant Temp",
#                 "Not in Auto",
#                 "Over Crank",
#                 "Over Speed",
#                 "High Battery Volts",
#                 "Low Battery Volts",
#                 "Low Coolant Level",
#                 "Oil Pressure Low",
#                 "Pre High Engine Temp",
#                 "Pre Low Oil Pressure",
#             ],
#             "customer": filter_customer_type,
#             "data_fn": datatable_report,
#         },
#         "FuelConsumptionReport": {
#             "logo": logo_url,
#             "value_names": ["Fuel Level", "Engine Hours", "KWH Generated"],
#             "customer": filter_customer_type,
#             "data_fn": fuel_consumption_report,
#         },
#     }
#
#
# def getCarbonePayloadForReport(
#     template_type, report_name, schedule, filter_customer_type
# ):
#     try:
#         titletext, logo_url, pioneer_logo = get_report_title_and_logo(
#             filter_customer_type, report_name
#         )
#
#         payload_config = get_payload_config(filter_customer_type, logo_url)
#
#         config = payload_config.get(report_name)
#         if not config:
#             return ""
#
#         data_fn = config["data_fn"]
#
#     except Exception as e:
#         print(f"DEBUG: getCarbonePayloadForReport - Exception: {e}")
#         return ""
#
#     if report_name == "WeeklyEnergyUsage":
#         values = config["value_names"]
#         start_date, end_date = get_week_dates()  # <<--- define here
#
#         json_dataUnserialized = WeeklyData(
#             start_date=start_date,
#             end_date=end_date,
#             # start_date="2025-04-17", end_date="2025-04-18",
#             customer=config["customer"],
#             target_time="10:00:00",
#             value_name=values,
#         )
#         json_data = json_dataUnserialized.to_serialized_json()
#         carbone_payload_data = structure_weekly_payload(
#             data=json_data,
#             custom_logo=config["logo"],
#             schedule=schedule,
#             template_type=template_type,
#             pioneer_logo=pioneer_logo,
#             report_name=report_name,
#             titletext=titletext,
#             filter_customer_type=filter_customer_type,
#         )
#         carbone_payload_data["start_date"] = start_date
#         carbone_payload_data["end_date"] = end_date
#     elif report_name == "DailyVehicleLocation":
#         customer = [config["customer"]]  # Always wrap in list
#         json_data = site_location_report(customers=customer)
#         carbone_payload_data = structure_location_payload(
#             data=json_data,
#             custom_logo=config["logo"],
#             schedule=schedule,
#             template_type=template_type,
#             pioneer_logo=pioneer_logo,
#             report_name=report_name,
#             titletext=titletext,
#         )
#     elif report_name == "FuelConsumptionReport":
#         customer = [config["customer"]]  # Always wrap in list
#         json_data = fuel_consumption_report(customers=customer)
#         carbone_payload_data = transform_to_simple_array(
#             data=json_data,
#             custom_logo=config["logo"],
#             schedule=schedule,
#             template_type=template_type,
#             pioneer_logo=pioneer_logo,
#             report_name=report_name,
#             titletext=titletext,
#         )
#
#     else:
#         json_data = data_fn(config["value_names"], config["customer"])
#
#         # json_data = data_fn(config["value_names"], config["customer"])
#         carbone_payload_data = structure_payload(
#             data=json_data,
#             custom_logo=config["logo"],
#             schedule=schedule,
#             template_type=template_type,
#             pioneer_logo=pioneer_logo,
#             report_name=report_name,
#             titletext=titletext,
#             filter_customer_type=filter_customer_type,
#         )
#         carbone_payload_data["start_date"] = ""
#         carbone_payload_data["end_date"] = ""
#
#     # .................
#
#     return carbone_payload_data
#
#
# def get_report_details_from_schedule(schedule: ReportSchedule):
#     """
#     Converts a ReportSchedule instance to a format expected by the carbone generator.
#     Example:
#         [
#             {
#                 "name": "AllDevice_EH",
#                 "formats": "pdf,html"
#             }
#         ]
#     """
#
#     file_types = ",".join(schedule.file_types)
#     column_headers = schedule.column_headers
#     filter_customer_type = schedule.filter_customer_type
#
#     return [
#         {
#             "name": schedule.report_type,
#             "formats": file_types,
#             "column_headers": column_headers,
#             "filter_customer_type": filter_customer_type,
#             "actual_report_name": schedule.report_name,
#         }
#     ]
#
#
# def get_template_carbone_id(report_type, file_type, tenant_ids):
#     # Treat htmlInline as regular HTML for template selection
#     file_type = "html" if file_type.lower() == "htmlinline" else file_type.lower()
#     template_file_type = "docx" if file_type == "pdf" else file_type
#
#     # Try tenant-specific template
#     template = (
#         ReportTemplate.objects.filter(
#             report_type=report_type,
#             templateFileType=template_file_type,
#             tenant_id__in=tenant_ids,
#         )
#         .order_by("-created_at")
#         .first()
#     )
#
#     # Fallback to global template if no tenant-specific one is found
#     if not template:
#         template = (
#             ReportTemplate.objects.filter(
#                 report_type=report_type,
#                 templateFileType=template_file_type,
#                 is_global=True,
#             )
#             .order_by("-created_at")
#             .first()
#         )
#
#     if template:
#         return template.carbone_id
#     else:
#         raise ValueError(
#             f"No template found for report: {report_type}, format: {file_type}"
#         )
#
#
# # report generation by picking schedule
# @api_view(["POST"])
# def triggerCarboneReportNow(request, schedule_id):
#     return trigger_carbone_report(schedule_id)
#
#
# # //celery task
# from django.http import HttpResponse
# import traceback
# import logging
#
# logger = logging.getLogger(__name__)
#
#
# def trigger_carbone_report(schedule_id):
#     try:
#         schedule = ReportSchedule.objects.get(id=schedule_id)
#         emailTo = schedule.email_to
#         reportDetails = get_report_details_from_schedule(schedule)
#         allReports = []
#
#         for detail in reportDetails:
#             try:
#                 report_name = detail.get("name")
#                 report_type = detail.get("report_type")
#                 filter_customer_type = detail.get("filter_customer_type")
#                 report_formats = detail["formats"].split(",")  # "html,pdf,xlsx"
#                 actual_report_name = detail.get("actual_report_name")
#
#                 for template_type in report_formats:
#                     try:
#                         tenant_names = schedule.tenant_names
#                         carbone_template_id = get_template_carbone_id(
#                             report_type=report_name,
#                             file_type=template_type.lower(),
#                             tenant_ids=tenant_names,
#                         )
#                         carbonePayloadData = getCarbonePayloadForReport(
#                             template_type, report_name, schedule, filter_customer_type
#                         )
#
#
#
#                         logger.info(
#                             f"Carbone Payload Data for {report_name}-{template_type}: {carbonePayloadData}"
#                         )
#
#                         report = generateCarboneReportCelery(
#                             template_type,
#                             carbone_template_id,
#                             carbonePayloadData,
#                             report_name,
#                         )
#
#
#                         allReports.append(
#                             {
#                                 "name": report_name,
#                                 "templateType": template_type,
#                                 "path": report["path"],
#                                 "content": report.get("content", b""),
#                             }
#                         )
#                     except Exception as e:
#                         logger.error(
#                             f"Failed to generate {report_name} in {template_type}: {e}\n{traceback.format_exc()}"
#                         )
#                         continue  # Skip this format
#
#             except Exception as e:
#                 h.error(
#                     f"Failed to process report detail: {detail}, error: {e}\n{traceback.format_exc()}"
#                 )
#                 continue
#
#         if not allReports:
#             return HttpResponse(
#                 "No reports generated. Check logs for details.", status=500
#             )
#
#         attachments = {}
#         file_content = ""
#         report_paths = {}
#         generated_formats = []
#
#         for report in allReports:
#             try:
#                 # Get filter_customer_type from the first element of reportDetails list
#                 customer_type = reportDetails[0].get("filter_customer_type", "all")
#                 customer_type_capitalized = (
#                     customer_type.title() if customer_type != "ALL" else "all"
#                 )
#                 customer_suffix = (
#                     "All Devices"
#                     if customer_type == "ALL"
#                     else customer_type_capitalized
#                 )
#                 template_extension = "html" if report["templateType"] == "htmlInline" else report["templateType"]
#                 filename = (
#                     f"{report['name']}_{customer_suffix}.{template_extension}"
#                 )
#
#                 template_type = report["templateType"]
#
#                 content = report["content"]
#
#                 logger.info(f"Saving report {filename} to S3.")
#                 if(template_type=="htmlInline"):
#                     saved_path = saveFileToS3(content, report["name"], 'html')
#                 saved_path = saveFileToS3(content, report["name"], template_type)
#                 report_paths[template_type] = saved_path
#
#                 generated_formats.append(template_type)
#                 if template_type != "htmlInline":
#                     attachments[filename] = content
#
#
#                 if template_type == "html" or template_type == "htmlInline":
#                     file_content = content.decode("utf-8")
#             except Exception as e:
#                 logger.error(
#                     f"Error while saving report {report['name']}: {e}\n{traceback.format_exc()}"
#                 )
#                 continue
#
#         try:
#
#             customer_name = get_customer_name_from_type(schedule.filter_customer_type)
#             report_category = reportDetails[0]["name"]
#             report_type_names = {
#                 "EngineHours": "Engine Hours",
#                 "FuelLevel": "Fuel Level",
#                 "DailySystemStatus": "Daily System Status",
#                 "WeeklyEnergyUsage": "Weekly Energy Usage ",
#                 "DailyVehicleLocation": "Daily Vehicle Location ",
#                 "DailyAlarmStatus": "Daily Alarm Status ",
#                 "FuelConsumptionReport": "Fuel Consumption Report",
#             }
#             report_type_label = report_type_names.get(report_category, "Report")
#
#             if CONSTANTS.EMAIL_SUBJECT:
#                 dev_prefix = CONSTANTS.EMAIL_SUBJECT
#             else:
#                 dev_prefix = ""
#
#             if filter_customer_type == "ALL":
#                 subject = f"{dev_prefix} e-Boost All Devices -{report_type_label}"
#             else:
#                 subject = f"{dev_prefix} e-Boost {customer_name}-{report_type_label}"
#             cc = []
#
#             gmail.username = CONSTANTS.EMAIL_ADDR
#             gmail.password = CONSTANTS.EMAIL_PASS
#             gmail.sender = formataddr((CONSTANTS.EMAIL_NAME, CONSTANTS.EMAIL_ADDR))
#
#             # Add automated message to email content
#             automated_message = "<p>This is an automated message from the e-Boost RealM monitoring system.</p>"
#             if file_content:
#                 email_html = f"{automated_message}{file_content}"
#             else:
#                 email_html = f"<p>Hello, please find the attached report.</p>{automated_message}"
#
#             gmail.send(
#                 receivers=emailTo,
#                 subject=subject,
#                 text="Hello, please find the attached report.\n\nThis is an automated message from the e-Boost RealM monitoring system.",
#                 html=email_html,
#                 attachments=attachments,
#                 cc=cc,
#                 sender=gmail.sender,
#             )
#         except Exception as e:
#             logger.error(f"Failed to send email: {e}\n{traceback.format_exc()}")
#             return HttpResponse(
#                 "Failed to send email. Check logs for details.", status=500
#             )
#
#         try:
#             # Handle htmlInline format
#             formats_for_description = generated_formats.copy()
#             if "htmlInline" in formats_for_description:
#                 if "html" in formats_for_description:
#                     formats_for_description.remove("htmlInline")
#                 else:
#                     formats_for_description.remove("htmlInline")
#                     formats_for_description.append("html")
#
#             log_report_generation(
#                 report_schedule_id=schedule_id,
#                 description=f"Triggered report(s) in formats: {', '.join(formats_for_description)}",
#                 email_sent=True,
#                 formats=formats_for_description,
#                 report_paths=report_paths,
#             )
#
#         except Exception as e:
#             logger.error(
#                 f"Failed to log report generation: {e}\n{traceback.format_exc()}"
#             )
#
#         return HttpResponse(
#             f"Email sent successfully to {emailTo} with report(s): {', '.join(generated_formats)}.",
#             status=200,
#         )
#
#     except ReportSchedule.DoesNotExist:
#         return HttpResponse("Invalid schedule ID provided.", status=404)
#
#     except Exception as e:
#         logger.critical(
#             f"Unhandled error in trigger_carbone_report: {e}\n{traceback.format_exc()}"
#         )
#         return HttpResponse(
#             f"Internal server error.\n\n{traceback.format_exc()}",
#             status=500,
#             content_type="text/plain",
#         )
#
#
# # ............template generation..................................
#
#
# def upload_template_to_carbone(file_obj):
#     """
#     Upload a template file to Carbone and return the carbone_id.
#     """
#     try:
#         files = {"template": (file_obj.name, file_obj, file_obj.content_type)}
#         headers = {
#             "Authorization": CONSTANTS.CARBONE_API_KEY,
#             "carbone-version": "5",
#         }
#
#         response = requests.post(
#             "https://api.carbone.io/template", headers=headers, files=files
#         )
#
#         if response.status_code != 200:
#             raise Exception(
#                 f"Carbone API error: {response.status_code} - {response.text}"
#             )
#
#         return response.json().get("data")
#
#     except Exception as e:
#         raise Exception(f"Failed to upload template to Carbone: {str(e)}")
#
#
# # @parser_classes([MultiPartParser, FormParser])
# # @permission_classes([IsAdminUser])
# @api_view(["POST"])
# def create_carbone_template(request):
#     try:
#         file_obj = request.FILES.get("file")
#         report_type = request.data.get("report_type")
#         file_type = request.data.get("file_type")
#         tenant_id = request.data.get("tenant_id", "")
#         # created_by = request.user.username
#
#         is_global = request.data.get("is_global", False)
#         tenant_id = request.data.get("tenant_id") if not is_global else None
#         column_headers = request.data.get("column_headers")
#         if isinstance(column_headers, str):
#             column_headers = json.loads(column_headers)
#         # Optional: raise error if both global and tenant_id are provided
#         if is_global and tenant_id:
#             return Response(
#                 {"error": "Cannot be both global and tenant-specific."}, status=400
#             )
#         # 1. Upload to S3
#         # s3_url = upload_file_to_s3(file_obj)
#
#         s3_url = "sample url"
#         # 2. Upload to Carbone using helper
#         carbone_response = upload_template_to_carbone(
#             file_obj
#         )  # {'templateId': 'c8d8a657624813a9de0a1a1fcc0fd095ef3a53bd0959391d7395e66db6d5e612', 'templateExtension': 'docx'}
#         file_obj.seek(0)
#         original_filename = file_obj.name
#         file_path = f"templates/{original_filename}"
#
#         content_file = ContentFile(file_obj.read(), name=original_filename)
#         saved_path = default_storage.save(file_path, content_file)
#
#         # 3. Save to DB
#         ReportTemplate.objects.create(
#             report_type=report_type,
#             templateFileType=carbone_response["templateExtension"],
#             tenant_id=tenant_id,
#             # created_by=created_by,
#             file=saved_path,
#             carbone_id=carbone_response["templateId"],
#             is_global=is_global,
#             column_headers=column_headers,
#         )
#
#         return Response(
#             {
#                 "message": "Template created successfully",
#                 "carboneId": carbone_response["templateId"],
#             },
#             status=201,
#         )
#
#     except Exception as e:
#         return Response({"error": str(e)}, status=500)
#
#
# @api_view(["GET"])
# def list_carbone_templates(request):
#     # Mappings from choices
#     REPORT_TYPE_LABELS = dict(ReportTemplate.REPORT_TYPE_CHOICES)
#     FILE_TYPE_LABELS = dict(ReportTemplate.FILE_TYPE_CHOICES)
#
#     # Fetch all ReportTemplate objects
#     templates = ReportTemplate.objects.all().values(
#         "id",
#         "report_type",
#         "templateFileType",
#         "is_global",
#         "tenant_id",
#         "created_at",
#         "column_headers",
#     )
#
#     grouped_templates = {}
#     for template in templates:
#         report_type = template["report_type"]
#         template_file_type = template.get("templateFileType", "Unknown")
#
#         if report_type not in grouped_templates:
#             grouped_templates[report_type] = {
#                 "id": template["id"],
#                 "report_type": report_type,
#                 "report_type_label": REPORT_TYPE_LABELS.get(report_type, report_type),
#                 "is_global": template["is_global"],
#                 "tenant_id": template["tenant_id"],
#                 "created_at": template["created_at"],
#                 "templateFileTypes": [template_file_type],
#                 "templateFileTypeLabels": [
#                     FILE_TYPE_LABELS.get(template_file_type, template_file_type)
#                 ],
#                 "column_headers": (
#                     template["column_headers"] if template_file_type == "html" else None
#                 ),
#             }
#         else:
#             grouped_templates[report_type]["templateFileTypes"].append(
#                 template_file_type
#             )
#             grouped_templates[report_type]["templateFileTypeLabels"].append(
#                 FILE_TYPE_LABELS.get(template_file_type, template_file_type)
#             )
#             if (
#                 not grouped_templates[report_type]["column_headers"]
#                 and template_file_type == "html"
#             ):
#                 grouped_templates[report_type]["column_headers"] = template[
#                     "column_headers"
#                 ]
#
#     response_data = list(grouped_templates.values())
#     return JsonResponse(response_data, safe=False)
#
#
# @api_view(["GET"])
# def fetch_report_schedules(request: Request):
#     recurrence = request.query_params.get("recurrence")
#     tenant = request.query_params.get("tenant")
#     created_by_customer = request.query_params.get("created_by_customer")
#     is_periodic = request.query_params.get("is_periodic")  # << ADD this
#
#     filters = {}
#
#     # Always exclude archived schedules
#     filters["is_archived"] = False
#
#     if recurrence:
#         filters["recurrence"] = recurrence
#     if created_by_customer:
#         filters["created_by_customer"] = created_by_customer
#     if tenant:
#         filters["tenant_names__contains"] = [tenant]
#     if is_periodic is not None:
#         # Convert "true"/"false" string to actual boolean
#         if is_periodic.lower() == "true":
#             filters["is_periodic"] = True
#         elif is_periodic.lower() == "false":
#             filters["is_periodic"] = False
#
#     report_schedules = ReportSchedule.objects.filter(**filters).order_by("-created_at")
#
#     schedules_data = []
#
#     for report in report_schedules:
#         periodic_task = PeriodicTask.objects.filter(
#             name=f"report-schedule-{report.id}"
#         ).first()
#
#         crontab_id = "N/A"
#         next_run_time = "N/A"
#
#         if periodic_task and periodic_task.crontab:
#             crontab = periodic_task.crontab
#             cron_expression = f"{crontab.minute} {crontab.hour} {crontab.day_of_month} {crontab.month_of_year} {crontab.day_of_week}"
#
#             base_time = datetime.now(timezone.utc)
#             cron_iter = croniter(cron_expression, base_time)
#             next_run = cron_iter.get_next(datetime)
#
#             tz = pytz.timezone(report.timezone)
#             if next_run.tzinfo is None:
#                 next_run = tz.localize(next_run)
#             else:
#                 next_run = next_run.astimezone(tz)
#
#             next_run_time = next_run.strftime("%Y-%m-%d")
#             crontab_id = crontab.id
#
#         schedules_data.append(
#             {
#                 "id": report.id,
#                 "report_type": report.report_type,
#                 "report_type_label": report.get_report_type_display(),
#                 "report_name": report.report_name,
#                 "file_types": report.file_types,
#                 "recurrence": report.recurrence,
#                 "column_headers": report.column_headers,
#                 "created_by_customer": report.created_by_customer,
#                 "filter_customer_type": report.filter_customer_type,
#                 "timezone": report.timezone,
#                 "hour": report.hour,
#                 "next_run_time": next_run_time,
#                 "email_to": report.email_to,
#                 "is_active": report.is_active,
#                 "created_at": report.created_at,
#                 "updated_at": report.updated_at,
#                 "crontab_id": crontab_id,
#                 "task_name": periodic_task.name if periodic_task else "N/A",
#                 "tenant": report.tenant_names,
#                 "appliedFor": "sampletenant",
#             }
#         )
#
#     return Response(schedules_data, status=status.HTTP_200_OK)
#
#
# @api_view(["PATCH"])
# def update_report_schedule_status(request, schedule_id):
#     try:
#         # Fetch the report schedule by ID
#         # report_schedule = ReportSchedule.objects.get(id=id)
#         report_schedule = ReportSchedule.objects.get(id=schedule_id)
#
#         # Update the 'is_active' field in the ReportSchedule
#         is_active = request.data.get("is_active", report_schedule.is_active)
#         report_schedule.is_active = is_active
#         report_schedule.save()
#
#         # Fetch the associated periodic task
#         periodic_task = PeriodicTask.objects.filter(
#             name=f"report-schedule-{id}"
#         ).first()
#
#         # If periodic task exists, update the 'enabled' field
#         if periodic_task:
#             # Update the 'enabled' field in PeriodicTask to reflect 'is_active' in ReportSchedule
#             periodic_task.enabled = is_active
#             periodic_task.save()
#
#         serializer = ReportScheduleSerializer(report_schedule)
#         return Response(
#             {
#                 "message": "Status updated and Periodic Task enabled flag updated",
#                 "data": serializer.data,
#             },
#             status=status.HTTP_200_OK,
#         )
#     except ReportSchedule.DoesNotExist:
#         return Response(
#             {"message": "ReportSchedule not found"}, status=status.HTTP_404_NOT_FOUND
#         )
#     except Exception as e:
#         return Response({"message": str(e)}, status=status.HTTP_400_BAD_REQUEST)
#
#
# # ..................reportschedle/...........
#
# # ..........................report schedule generation.....................
#
#
# def sync_report_schedule_task(
#     schedule_id: int,
#     hour: str,
#     recurrence: str,
#     is_active: bool,
#     is_periodic: bool = True,
#     task_name_prefix: str = "report-schedule",
#     task_path: str = "crudops.tasks.execute_report_schedule",
# ):
#     try:
#         # Fetch the ReportSchedule instance to get the timezone
#         schedule = ReportSchedule.objects.get(id=schedule_id)
#         timezone_str = schedule.timezone
#
#     except ReportSchedule.DoesNotExist:
#         timezone_str = "America/Chicago"  # Fallback to default if schedule not found
#
#     """
#     Create or update a django-celery-beat PeriodicTask for a ReportSchedule.
#     """
#     if not is_periodic:
#         # It's a one-time report, no periodic task needed
#         return
#     cron_kwargs = {
#         "minute": "0",
#         "hour": str(hour) if hour and hour != "*" else "*",
#         "day_of_month": "*",
#         "month_of_year": "*",
#         "day_of_week": "*",
#         "timezone": timezone_str,
#     }
#
#     if recurrence == "daily":
#         # every day at given hour
#         pass
#
#     elif recurrence == "weekly":
#         # every Sunday (last day of week)
#         cron_kwargs["day_of_week"] = "0"  # Sunday in cron
#
#     elif recurrence == "monthly":
#
#         cron_kwargs["day_of_month"] = "1"
#
#     elif recurrence == "yearly":
#         cron_kwargs["day_of_month"] = "31"
#         cron_kwargs["month_of_year"] = "12"
#
#     # Create or get crontab
#     crontab, _ = CrontabSchedule.objects.get_or_create(**cron_kwargs)
#
#     name = f"{task_name_prefix}-{schedule_id}"
#     defaults = {
#         "crontab": crontab,
#         "task": task_path,
#         "args": json.dumps([schedule_id]),
#         "enabled": is_active,
#     }
#
#     pt, _ = PeriodicTask.objects.update_or_create(name=name, defaults=defaults)
#     return pt
#
#
# class ReportScheduleViewSet(viewsets.ModelViewSet):
#     """
#     CRUD for ReportSchedule model, synchronized with django-celery-beat.
#     """
#
#     serializer_class = ReportScheduleSerializer
#     queryset = ReportSchedule.objects.all()
#
#     def get_queryset(self):
#         queryset = super().get_queryset()
#         recurrence = self.request.query_params.get("recurrence")
#         tenant = self.request.query_params.get("tenant")
#         is_periodic = self.request.query_params.get("is_periodic")
#         filter_customer_type = self.request.query_params.get("filter_customer_type")
#         created_by_customer = self.request.query_params.get("created_by_customer")
#         timezoneL = self.request.query_params.get("timezone")
#         if recurrence:
#             queryset = queryset.filter(recurrence=recurrence)
#         if tenant:
#             queryset = queryset.filter(tenant_names__contains=[tenant])
#         if is_periodic is not None:
#             if is_periodic.lower() == "true":
#                 queryset = queryset.filter(is_periodic=True)
#             elif is_periodic.lower() == "false":
#                 queryset = queryset.filter(is_periodic=False)
#         if filter_customer_type:
#             queryset = queryset.filter(filter_customer_type=filter_customer_type)
#         if created_by_customer:
#             queryset = queryset.filter(created_by_customer=created_by_customer)
#
#         return queryset
#
#     def perform_create(self, serializer):
#         created_by_customer = self.request.data.get("created_by_customer")
#         filter_customer_type = self.request.data.get("filter_customer_type")
#         schedule = serializer.save(
#             created_by_customer=created_by_customer,
#             filter_customer_type=filter_customer_type,
#         )
#         sync_report_schedule_task(
#             schedule.id,
#             schedule.hour,
#             schedule.recurrence,
#             schedule.is_active,
#             schedule.is_periodic,
#         )
#
#     def perform_update(self, serializer):
#         created_by_customer = self.request.data.get("created_by_customer")
#         filter_customer_type = self.request.data.get("filter_customer_type")
#         schedule = serializer.save(
#             created_by_customer=created_by_customer,
#             filter_customer_type=filter_customer_type,
#         )
#         sync_report_schedule_task(
#             schedule.id,
#             schedule.hour,
#             schedule.recurrence,
#             schedule.is_active,
#             schedule.is_periodic,
#         )
#
#     def perform_destroy(self, instance):
#         # Delete the periodic task first
#         task_name = f"report-schedule-{instance.id}"
#         PeriodicTask.objects.filter(name=task_name).delete()
#         instance.delete()
#
#
# def log_report_generation(
#     report_schedule_id,
#     description=None,
#     email_sent=False,
#     formats=None,
#     report_paths=None,
# ):
#     try:
#
#         report_schedule = ReportSchedule.objects.get(id=report_schedule_id)
#         ReportLog.objects.create(
#             report_schedule=report_schedule,
#             description=description,
#             email_sent=email_sent,
#             formats=formats or [],
#             report_paths=report_paths or {},
#         )
#     except ReportSchedule.DoesNotExist:
#         # Handle the case where the report schedule does not exist
#         pass
#
#
# def saveFileToS3(carbone_file_content, report_name, template_type):
#     try:
#
#         if(template_type=="htmlInline"):
#             template_type="html"
#
#         timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
#         unique_filename = f"{report_name}_{timestamp}.{template_type}"
#
#         content_file = ContentFile(carbone_file_content)
#
#         saved_path = default_storage.save(unique_filename, content_file)
#         return saved_path
#     except Exception as e:
#
#         return None
#
#
# def getFileFromS3(filePath):
#     try:
#         # Check if the file exists in storage
#         fileExist = default_storage.exists(filePath)
#         if not fileExist:
#             return None
#
#         # Open the file from storage (S3 in this case)
#         with default_storage.open(filePath, "rb") as file:
#             file_content = file.read()
#
#         # Return the file content as bytes
#         return file_content
#
#     except Exception as e:
#         return None
#
#
# def deleteFileFromS3(filePath):
#     """
#     Delete a file from S3 storage.
#
#     """
#     try:
#         # Check if the file exists in storage
#         if default_storage.exists(filePath):
#
#             default_storage.delete(filePath)
#
#         return True
#     except Exception as e:
#         logger.error(f"Error deleting file {filePath} from S3: {str(e)}")
#         return False
#
#
# @api_view(["GET"])
# def download_carbone_report_now(request):
#     try:
#         report_schedule_id = request.query_params.get("report_schedule_id")
#         file_type = request.query_params.get("file_type", "html").lower()
#
#         if not report_schedule_id:
#             return Response({"error": "report_schedule_id is required."}, status=400)
#
#         schedule = ReportSchedule.objects.get(id=report_schedule_id)
#
#         report_type = schedule.report_type
#
#         filter_customer_type = schedule.filter_customer_type
#
#         if not report_type:
#             return Response(
#                 {"error": "report_type is required in schedule."}, status=400
#             )
#
#         # Step 1: Generate payload
#         template_type = file_type
#         carbonePayloadData = getCarbonePayloadForReport(
#             template_type, report_type, schedule, filter_customer_type
#         )
#
#
#         # raise Http404("The requested page was not found.")
#         if not carbonePayloadData:
#             return Response({"error": "Failed to generate payload."}, status=400)
#
#         # Step 2: Get the template ID
#         tenant_ids = ["tenant1"]  # Can be dynamic later
#         try:
#             carbone_template_id = get_template_carbone_id(
#                 report_type=report_type, file_type=file_type, tenant_ids=tenant_ids
#             )
#         except ValueError as e:
#
#             return Response(
#                 {"error": "No matching Carbone template found."}, status=404
#             )
#
#         # Step 3: Generate report using Carbone API
#         # report = generateCarboneReport(file_type, carbone_template_id, carbonePayloadData)
#         report = generateCarboneReportCelery(
#             file_type, carbone_template_id, carbonePayloadData, report_type
#         )
#
#         if not report or "content" not in report:
#             return Response({"error": "Failed to generate report."}, status=500)
#
#         # Step 4: Optionally log report generation
#         file_content = report["content"]
#         # Use 'html' extension for htmlInline
#         extension = "html" if file_type == "htmlInline" else file_type
#         filename = f"{report_type}.{extension}"
#         storage_path = f"reports/{filename}"
#
#         # Step 4: Save to storage
#         # Use the same extension for S3 storage
#         saved_path = saveFileToS3(file_content, report_type, report["templateType"])
#
#         # if file_type == "htmlinline":
#         #     with open(saved_path, "r") as f:
#         #         file_content = f.read()
#         #     log_report_generation(
#         #         report_schedule_id=report_schedule_id,
#         #         description=f"Generated {report_type} report in htmlinline format.",
#         #         email_sent=False,
#         #         formats=["htmlinline"],
#         #         report_paths={"htmlinline": saved_path},
#         #     )
#         #     return Response({"fileContent": file_content, "fileType": "htmlinline"})
#
#         log_report_generation(
#             report_schedule_id=report_schedule_id,
#             description=f"Generated {report_type} report in {file_type.upper()} format.",
#             email_sent=False,
#             formats=[file_type],
#             report_paths={file_type: saved_path},
#         )
#
#         # Step 5: Return as file download
#         file_content = report["content"]
#
#         response = HttpResponse(file_content, content_type="application/octet-stream")
#         response["Content-Disposition"] = f'attachment; filename="{filename}"'
#
#         return response
#
#     except Exception as e:
#
#         return Response({"error": "Internal server error"}, status=500)
#
#
# class ReportLogListView(generics.ListAPIView):
#     serializer_class = ReportLogSerializer
#
#     def get_queryset(self):
#         queryset = (
#             ReportLog.objects.select_related("report_schedule")
#             .all()
#             .order_by("-created_at")
#         )
#         report_schedule_id = self.request.query_params.get("report_schedule")
#         if report_schedule_id:
#             queryset = queryset.filter(report_schedule_id=report_schedule_id)
#         return queryset
#
#
# class WeeklyData:
#     """Given a start date, end date, target time, it fetches values for each day
#     for the target time. It also fetches the closest reading for that target time"""
#
#     def __init__(self, start_date, end_date, target_time, value_name, customer):
#         self.start_date = start_date
#         self.end_date = end_date
#         self.target_time = datetime.strptime(target_time, "%H:%M:%S").time()
#         self.value_name = value_name
#         self.customer = customer
#         self.site_ids = []
#
#     def get_target_datetimes(self):
#         start_date_obj = datetime.strptime(self.start_date, "%Y-%m-%d")
#         end_date_obj = datetime.strptime(self.end_date, "%Y-%m-%d")
#         days = (end_date_obj - start_date_obj).days + 1
#         return [
#             datetime.combine(start_date_obj + timedelta(days=i), self.target_time)
#             for i in range(days)
#         ]
#
#     def get_target_dates(self):
#         """Get list of dates for fuel level queries"""
#         start_date_obj = datetime.strptime(self.start_date, "%Y-%m-%d")
#         end_date_obj = datetime.strptime(self.end_date, "%Y-%m-%d")
#         days = (end_date_obj - start_date_obj).days + 1
#         return [
#             start_date_obj + timedelta(days=i)
#             for i in range(days)
#         ]
#
#     def get_closest_reading(self, target_dt):
#         """To be used to get the *closest reading* for the target datetime"""
#         res = (
#             DataTable.objects.filter(
#                 value_name=self.value_name, value_datetime__date=target_dt.date()
#             )
#             .annotate(time_diff=F("value_datetime") - target_dt)
#             .order_by("time_diff")
#             .first()
#         )
#         return res
#
#     def get_fuel_level_for_day(self, target_date):
#         """Get fuel level data for a specific day (bchydro customer)"""
#         try:
#             # Get fuel level data for the entire day from BCH-Fuel source
#             fuel_readings = (
#                 DataTable.objects.filter(
#                     value_name="Fuel Level",
#                     value_datetime__date=target_date.date(),
#                     source_id="BCH-Fuel",
#                     site_id__in=self.site_ids,
#                 )
#                 .order_by("value_datetime")
#                 .values(
#                     "value_datetime",
#                     "value_name",
#                     "value",
#                     "value_type",
#                     "equipment_name",
#                     "equipment_id",
#                     "site_id",
#                     "source_id",
#                 )
#             )
#
#             fuel_readings_list = list(fuel_readings)
#
#             # Transform the fuel data to use bluepillar source and Gen_01 equipment
#             transformed_readings = []
#             for reading in fuel_readings_list:
#                 # Check if this site has Gen_01 equipment
#                 if self.site_has_gen01(reading['site_id']):
#                     transformed_reading = reading.copy()
#                     transformed_reading['source_id'] = 'bluepillar'
#                     transformed_reading['equipment_name'] = 'Gen_01'
#                     transformed_reading['equipment_id'] = self.get_gen01_equipment_id(reading['site_id'])
#                     transformed_readings.append(transformed_reading)
#
#             return transformed_readings
#         except Exception as e:
#             return None
#
#     def site_has_gen01(self, site_id):
#         """Check if a site has Gen_01 equipment"""
#         try:
#             return DataTable.objects.filter(
#                 site_id=site_id,
#                 equipment_name="Gen_01"
#             ).exists()
#         except Exception:
#             return False
#
#     def get_gen01_equipment_id(self, site_id):
#         """Get the equipment_id for Gen_01 at a specific site"""
#         try:
#             gen01_record = DataTable.objects.filter(
#                 site_id=site_id,
#                 equipment_name="Gen_01"
#             ).first()
#             return gen01_record.equipment_id if gen01_record else None
#         except Exception:
#             return None
#
#     def fetch_readings(self):
#         customer_results = {}
#         tenants = [self.customer]
#         if self.customer == "ALL":
#             tenants = Tenant.objects.all()
#
#         for tenant in tenants:
#             results = []
#             if isinstance(tenant, Tenant):
#                 schema = tenant.schema_name
#             else:
#                 schema = tenant
#
#             with schema_context(schema):
#                 try:
#                     self.site_ids = list(
#                         Sites.objects.values_list("id", flat=True)
#                     )  # ✅ Like in datatable_report
#                 except Exception as e:
#                     continue
#
#                 # Handle Fuel Level separately for bchydro customer
#                 if schema == "bchydro" and "Fuel Level" in self.value_name:
#                     # Split value_name into fuel and non-fuel values
#                     fuel_values = [v for v in self.value_name if v == "Fuel Level"]
#                     non_fuel_values = [v for v in self.value_name if v != "Fuel Level"]
#
#                     # Handle fuel level data (once per day)
#                     for target_date in self.get_target_dates():
#                         fuel_readings = self.get_fuel_level_for_day(target_date)
#                         if fuel_readings:
#                             results.extend(fuel_readings)
#
#                     # Handle non-fuel data with specific target times
#                     if non_fuel_values:
#                         temp_value_name = self.value_name
#                         self.value_name = non_fuel_values
#                         for target_dt in self.get_target_datetimes():
#                             reading = self.get_readings(target_dt)
#                             if reading:
#                                 results.extend(reading)
#                         self.value_name = temp_value_name
#                 else:
#                     # Regular processing for non-bchydro customers or non-fuel data
#                     for target_dt in self.get_target_datetimes():
#                         reading = self.get_readings(target_dt)
#                         if reading:
#                             results.extend(reading)
#
#             customer_results[schema] = results
#
#         print("customer_results", customer_results)
#         return customer_results
#
#     def get_readings(self, target_dt):
#         """To be used to get the readings for the target datetime"""
#         try:
#             readings = (
#                 DataTable.objects.filter(
#                     value_name__in=self.value_name,
#                     value_datetime=target_dt,
#                     site_id__in=self.site_ids,
#                 )
#                 .order_by("value_name")
#                 .values(
#                     "value_datetime",
#                     "value_name",
#                     "value",
#                     "value_type",
#                     "equipment_name",
#                     "equipment_id",
#                     "site_id",
#                     "source_id",
#                 )
#             )
#
#             readings_list = list(readings)
#             return readings_list
#         except Exception as e:
#             return None
#
#     def convert_str_to_dateobject(self, date_str):
#         date_object = datetime.strptime(date_str, "%Y-%m-%d").date()
#         return date_object
#
#     def to_serialized_json(self):
#         readings_by_schema = self.fetch_readings()
#         combined_response = []
#
#         for schema, records in readings_by_schema.items():
#             with schema_context(schema):
#                 # Get all involved site_ids from the records
#                 site_ids = list({r.get("site") or r.get("site_id") for r in records})
#                 sites_queryset = Sites.objects.filter(id__in=site_ids)
#                 site_serializer = BasicSiteSerializer(sites_queryset, many=True)
#                 site_details_map = {site["id"]: site for site in site_serializer.data}
#
#                 # Initialize per-site response
#                 response_data = [
#                     {
#                         "site_id": site_id,
#                         "site_details": site_details_map.get(site_id, {}),
#                         "equipment_data": [],
#                     }
#                     for site_id in site_ids
#                 ]
#
#                 # Mapping for fast access
#                 site_response_map = {entry["site_id"]: entry for entry in response_data}
#
#                 # Group data per site and per equipment
#                 for r in records:
#                     site_id = r.get("site") or r.get("site_id")
#                     equipment_id = r.get("equipment_id")
#                     equipment_name = r.get("equipment_name")
#
#                     if not (site_id and equipment_id):
#                         continue
#
#                     equipment_data = site_response_map[site_id]["equipment_data"]
#
#                     # Check if equipment already added
#                     equipment_entry = next(
#                         (
#                             e
#                             for e in equipment_data
#                             if e["equipment_id"] == equipment_id
#                         ),
#                         None,
#                     )
#                     if not equipment_entry:
#                         equipment_entry = {
#                             "equipment_id": equipment_id,
#                             "LiveStatus": "last-known-data",  # Weekly data = historical
#                             "data": [],
#                         }
#                         equipment_data.append(equipment_entry)
#
#                     equipment_entry["data"].append(
#                         {
#                             "value_name": r["value_name"],
#                             "value": r["value"],
#                             "value_datetime": r["value_datetime"],
#                             "source_id": r.get(
#                                 "source_id", "unknown"
#                             ),  # Add if not present
#                             "equipment_name": equipment_name,
#                             "equipment_id": equipment_id,
#                             "site": site_id,
#                         }
#                     )
#
#                 # Wrap under schema
#                 combined_response.append({schema: response_data})
#
#         return convert_django_objs_to_dict(combined_response)
#
#
#
# @api_view(['PATCH'])
# def archive_report_schedule(request, schedule_id):
#     """
#     Archive a report schedule by ID.
#     Sets is_archived to True and is_active to False for the specified report schedule.
#     """
#     try:
#         # Get the schedule or return 404 if not found
#         schedule = ReportSchedule.objects.get(id=schedule_id)
#
#         # Update the 'is_archived' and 'is_active' fields
#         schedule.is_archived = True
#         schedule.is_active = False
#         schedule.save()
#
#         # If this is a periodic task, disable the associated periodic task
#         if getattr(schedule, 'is_periodic', False) == True:
#             task_name = f"report-schedule-{schedule.id}"
#             periodic_task = PeriodicTask.objects.filter(name=task_name).first()
#
#             if periodic_task:
#                 periodic_task.enabled = False
#                 periodic_task.save()
#
#         serializer = ReportScheduleSerializer(schedule)
#         return Response(
#             {
#                 "message": "Report schedule archived successfully",
#                 "data": serializer.data,
#             },
#             status=status.HTTP_200_OK,
#         )
#
#     except ReportSchedule.DoesNotExist:
#         return Response(
#             {"error": "Report schedule not found"},
#             status=status.HTTP_404_NOT_FOUND
#         )
#     except Exception as e:
#         logger.error(f"Error archiving report schedule: {str(e)}")
#         return Response(
#             {"error": "An error occurred while archiving the report schedule"},
#             status=status.HTTP_500_INTERNAL_SERVER_ERROR
#         )
#
# @api_view(['DELETE'])
# def delete_report_schedule(request, schedule_id):
#     """
#     Delete a report schedule by ID.
#     """
#     try:
#         # Get the schedule or return 404 if not found
#         schedule = ReportSchedule.objects.get(id=schedule_id)
#
#         # Get the periodic task and crontab if this is a periodic task
#         if getattr(schedule, 'is_periodic', False) == True:
#
#             # Find and delete the periodic task
#             task_name = f"report-schedule-{schedule.id}"
#             periodic_task = PeriodicTask.objects.filter(name=task_name).first()
#             if periodic_task:
#                 # Store the crontab ID before deleting the task
#                 crontab_id = periodic_task.crontab_id
#                 # Delete the periodic task
#                 periodic_task.delete()
#                 # If there's an associated crontab, check if it's used by other tasks
#                 if crontab_id:
#                     crontab = CrontabSchedule.objects.filter(id=crontab_id).first()
#                     if crontab and not PeriodicTask.objects.filter(crontab=crontab).exists():
#                         # Only delete the crontab if no other tasks are using it
#                         crontab.delete()
#
#         # Delete all related report logs and their associated S3 files
#         report_logs = ReportLog.objects.filter(report_schedule=schedule)
#         for log in report_logs:
#             # Delete all files in report_paths if they exist
#             if hasattr(log, 'report_paths') and isinstance(log.report_paths, dict):
#                 for file_path in log.report_paths.values():
#                     if file_path:  # Only try to delete if path exists
#                         deleteFileFromS3(file_path)
#
#
#         # Now delete all the log entries
#         report_logs.delete()
#
#         # Finally, delete the schedule
#         schedule.delete()
#
#         return Response(
#             {"message": "Report schedule and all related logs deleted successfully"},
#             status=status.HTTP_204_NO_CONTENT
#         )
#
#     except ReportSchedule.DoesNotExist:
#         return Response(
#             {"error": "Report schedule not found"},
#             status=status.HTTP_404_NOT_FOUND
#         )
#     except Exception as e:
#         logger.error(f"Error deleting report schedule: {str(e)}")
#         return Response(
#             {"error": "An error occurred while deleting the report schedule"},
#             status=status.HTTP_500_INTERNAL_SERVER_ERROR
#         )
#
#
#
# @api_view(["GET"])
# def downloadReportFromLog(request):
#     report_log_id = request.query_params.get("report_log_id")
#     file_type = request.query_params.get("file_type", "pdf")  # Default to 'pdf'
#
#     # Get the report log based on the report_schedule_id
#     report_log = ReportLog.objects.filter(id=report_log_id).first()
#
#     if not report_log:
#         return Response({"error": "Report not found."}, status=404)
#
#     report_paths = report_log.report_paths
#
#     if file_type not in report_paths:
#         return Response({"error": "File type not available."}, status=400)
#
#     file_path = report_paths[file_type]
#
#     # Fetch the file content from S3
#     file_content = getFileFromS3(file_path)
#
#     if not file_content:
#         return Response({"error": "File could not be retrieved from S3."}, status=500)
#
#     # Return the base64-encoded file content
#     file_content_base64 = base64.b64encode(file_content).decode("utf-8")
#     return Response({"fileContent": file_content_base64, "fileType": file_type})
