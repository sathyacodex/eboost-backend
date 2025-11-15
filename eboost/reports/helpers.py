from django.db.models import Max, Q, F
from django.utils.timezone import now
from django_tenants.utils import schema_context
from loguru import logger

from tenant.models import Tenant

from client.models import Sites,DataTable

from micro_apis.serializers import BasicSiteSerializer

from utils.functions import convert_django_objs_to_dict
from bs4 import BeautifulSoup
import io
import zipfile
from openpyxl import load_workbook
from openpyxl.styles import Font
from datetime import datetime, timedelta, time

from xhtml2pdf import pisa
from io import BytesIO
import pytz
from collections import defaultdict

from micro_apis.views import site_location_report, fuel_consumption_report
from sharedapp.models import ReportSchedule, ReportTemplate, ReportLog

utc = pytz.utc
pst = pytz.timezone("US/Pacific")


def datatable_report(target_value_name=["Engine Hours"], customer="ALL"):
    """Returns live_bp_values of all sites/equipments under a customer"""
    logger.info(f"Starting datatable report generation: target_value_name={target_value_name}, customer={customer}")

    current_utc_time = now()  # Use Django's timezone-aware `now()`
    logger.debug(f"Current UTC time: {current_utc_time}")

    response_data = []
    combined_data = []

    # if 'customer' is passsed, that schema will be opened, else ALL
    if customer == "ALL":
        logger.info("Fetching all tenants for ALL customer mode")
        tenants = Tenant.objects.all()
        logger.info(f"Found {len(tenants)} tenants to process")
    else:
        tenants = [customer]  # must be an array even if single str
        logger.info(f"Processing single customer: {customer}")

    for tenant in tenants:
        if isinstance(tenant, Tenant):
            schema_name = tenant.schema_name
            logger.info(f"Processing tenant object: schema_name={schema_name}")
        else:
            schema_name = tenant  # customer as arguement
            logger.info(f"Processing customer string: schema_name={schema_name}")

        logger.info(f"Switching to schema context: {schema_name}")
        with schema_context(schema_name):
            try:
                # Get all sites associated with the customer
                logger.info("Fetching all sites for current schema")
                sites_queryset = Sites.objects.all()
                sites = list(sites_queryset.values_list("id", flat=True))
                logger.info(f"Found {len(sites)} sites in schema {schema_name}")
            except Exception as e:
                logger.error(f"Error fetching sites in schema {schema_name}: {str(e)}")
                return ({"detail": f"Error fetching sites: {str(e)}"},)

            logger.debug("Serializing site details")
            site_serializer = BasicSiteSerializer(sites_queryset, many=True)
            site_details_map = {site["id"]: site for site in site_serializer.data}
            logger.debug(f"Created site details map with {len(site_details_map)} entries")

            # Initialize response with site details for all sites
            logger.info("Initializing response data structure with site details")
            response_data = [
                {
                    "site_id": site_id,
                    "site_details": site_details_map.get(site_id, {}),
                    "equipment_data": [],
                }
                for site_id in sites
            ]
            logger.debug(f"Initialized response_data with {len(response_data)} site entries")

            # Fetch latest timestamps for all equipment across filtered sites
            try:
                logger.info("Fetching latest timestamps for equipment data")
                latest_data = (
                    DataTable.objects.filter(
                        site_id__in=sites, equipment_id__isnull=False
                    )
                    .values("site_id", "equipment_id")
                    .annotate(latest_value_datetime=Max("value_datetime"))
                )
                logger.info(f"Found latest data for {len(latest_data)} site-equipment combinations")
            except Exception as e:
                logger.error(f"Error fetching latest data in schema {schema_name}: {str(e)}")
                return ({"detail": f"Error fetching latest data: {str(e)}"},)

            # If there's no data in DataTable, return the response with just site details
            if not latest_data:
                logger.warning(f"No data found in DataTable for schema {schema_name}, continuing to next tenant")
                # return Response(response_data, status=status.HTTP_200_OK)
                continue

            # Build a Q object to filter all data matching the latest timestamps
            logger.info("Building query filters for latest timestamp data")
            filters = Q()
            filter_count = 0
            for item in latest_data:
                filters |= Q(
                    site_id=item["site_id"],
                    equipment_id=item["equipment_id"],
                    value_datetime=item["latest_value_datetime"],
                    value_name__in=target_value_name,
                )
                filter_count += 1
            logger.debug(f"Built {filter_count} filter conditions")

            # Fetch all data matching the filters in one query
            try:
                logger.info("Executing filtered query for all matching data")
                all_data = DataTable.objects.filter(filters)
                logger.info(f"Retrieved {len(all_data)} data entries from DataTable")
            except Exception as e:
                logger.error(f"Error fetching filtered data in schema {schema_name}: {str(e)}")
                return {"detail": f"Error fetching data: {str(e)}"}

            # Create a map of site_id to response object for easier updating
            logger.debug("Creating response map for data organization")
            response_map = {item["site_id"]: item for item in response_data}

            # Organize data into the response structure
            logger.info("Organizing data into response structure")
            processed_entries = 0
            live_count = 0
            last_known_count = 0

            for entry in all_data:
                site_id = entry.site_id
                equipment_id = entry.equipment_id
                value_datetime = entry.value_datetime

                if not value_datetime:
                    logger.debug(
                        f"Skipping entry with no value_datetime: site_id={site_id}, equipment_id={equipment_id}")
                    continue

                time_difference = current_utc_time - value_datetime
                live_flag = (
                    "live"
                    if time_difference.total_seconds() < 45 * 60
                    else "last-known-data"
                )

                if live_flag == "live":
                    live_count += 1
                else:
                    last_known_count += 1

                # Find the existing equipment data or create new
                equipment_data = response_map[site_id]["equipment_data"]
                equipment_entry = next(
                    (
                        item
                        for item in equipment_data
                        if item["equipment_id"] == equipment_id
                    ),
                    None,
                )

                if not equipment_entry:
                    logger.debug(f"Creating new equipment entry: equipment_id={equipment_id}, live_status={live_flag}")
                    equipment_entry = {
                        "equipment_id": equipment_id,
                        "LiveStatus": live_flag,
                        "data": [],
                    }
                    equipment_data.append(equipment_entry)

                equipment_entry["data"].append(
                    {
                        "value_name": entry.value_name,
                        "value": entry.value,
                        "value_datetime": entry.value_datetime,
                        "source_id": entry.source_id,
                        "equipment_name": entry.equipment_name,
                        "equipment_id": entry.equipment_id,
                        "site": entry.site_id,
                    }
                )
                processed_entries += 1

                # combined_data.append({schema_name: equipment_entry})

            logger.info(
                f"Data processing completed for schema {schema_name}: {processed_entries} entries processed, {live_count} live, {last_known_count} last-known")

            # If we need reponse under customer name, use below reponse
            combined_data.append({schema_name: response_data})
            logger.debug(f"Added schema {schema_name} data to combined_data")

    logger.info(f"Datatable report generation completed: processed {len(combined_data)} schemas")
    result = convert_django_objs_to_dict(combined_data)
    logger.info("Django objects converted to dictionary format")
    return result


def convert_history_urls_to_links(html_content):
    logger.info("Starting HTML URL to links conversion")
    logger.debug(f"HTML content length: {len(html_content)} characters")

    soup = BeautifulSoup(html_content, "html.parser")
    logger.debug("HTML content parsed with BeautifulSoup")

    rows = soup.find_all("tr")
    logger.info(f"Found {len(rows)} table rows to process")

    converted_count = 0
    skipped_count = 0

    for row_index, row in enumerate(rows):
        cells = row.find_all("td")
        if not cells:
            logger.debug(f"Skipping row {row_index} - no table cells found")
            continue  # skip non-data rows

        history_cell = cells[-1]
        url_text = history_cell.get_text(strip=True)
        logger.debug(f"Processing row {row_index}, last cell text: '{url_text}'")

        if url_text == "--" or not url_text.strip():
            logger.debug(f"Skipping row {row_index} - empty or placeholder content")
            skipped_count += 1
            continue

        if url_text.startswith("http://") or url_text.startswith("https://"):
            logger.debug(f"Converting URL to link in row {row_index}: {url_text}")
            link_tag = soup.new_tag("a", href=url_text, target="_blank")
            link_tag.string = "View History"
            history_cell.clear()
            history_cell.append(link_tag)
            converted_count += 1
            logger.debug(f"Successfully converted URL to 'View History' link")
        else:
            logger.debug(f"Skipping row {row_index} - not a valid URL")
            skipped_count += 1

    logger.info(f"HTML URL conversion completed: {converted_count} URLs converted, {skipped_count} rows skipped")
    result = str(soup)
    logger.debug(f"Final HTML length: {len(result)} characters")
    return result


def convert_excel_history_to_hyperlinks(excel_content):
    """
    Convert URLs in excel to hyperlinks, starting from row 9
    """
    logger.info("Starting Excel URL to hyperlinks conversion")
    logger.debug(f"Excel content size: {len(excel_content)} bytes")

    try:
        # First, fix the missing sharedStrings.xml if needed
        logger.info("Checking and fixing Excel file structure")
        excel_file = io.BytesIO(excel_content)

        with zipfile.ZipFile(excel_file, 'r') as original_zip:
            file_list = original_zip.namelist()
            logger.debug(f"Excel file contains {len(file_list)} internal files")

            if 'xl/sharedStrings.xml' not in file_list:
                logger.warning("Missing sharedStrings.xml, creating fixed Excel file")
                fixed_excel = io.BytesIO()
                with zipfile.ZipFile(fixed_excel, 'w', zipfile.ZIP_DEFLATED) as new_zip:
                    # Copy all files
                    for item in file_list:
                        data = original_zip.read(item)
                        new_zip.writestr(item, data)

                    # Add minimal sharedStrings.xml
                    shared_strings = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"/>'''
                    new_zip.writestr('xl/sharedStrings.xml', shared_strings)
                    logger.debug("Added minimal sharedStrings.xml to Excel file")

                fixed_excel.seek(0)
                excel_content = fixed_excel.getvalue()
                logger.info("Excel file structure fixed successfully")
            else:
                logger.debug("Excel file structure is valid, no fixing needed")

        # Now use openpyxl
        logger.info("Loading Excel workbook with openpyxl")
        excel_file = io.BytesIO(excel_content)
        workbook = load_workbook(excel_file)
        worksheet = workbook.active
        logger.info(f"Loaded worksheet with {worksheet.max_row} rows and {worksheet.max_column} columns")

        # Define hyperlink style
        hyperlink_font = Font(color="0000FF", underline="single")
        logger.debug("Defined hyperlink font style")

        urls_converted = 0

        # Process rows starting from row 9
        logger.info("Processing rows starting from row 9 for URL conversion")
        for row_num in range(9, worksheet.max_row + 1):
            logger.debug(f"Processing row {row_num}")

            # Check from 3rd column onwards for URLs
            for col_num in range(3, worksheet.max_column + 1):
                cell = worksheet.cell(row=row_num, column=col_num)

                if cell.value:
                    cell_value = str(cell.value).strip()

                    # Check if it's a URL (but not an image URL)
                    if (cell_value.startswith(('http://', 'https://')) and
                            'image' not in cell_value.lower() and
                            cell_value != '--'):
                        logger.debug(f"Converting URL to hyperlink at row {row_num}, col {col_num}: {cell_value}")
                        # Convert to hyperlink
                        cell.value = "View History"
                        cell.hyperlink = cell_value
                        cell.font = hyperlink_font

                        urls_converted += 1

                        # Break after finding first URL in this row (optional)
                        break

        logger.info(f"URL conversion completed: {urls_converted} URLs converted to hyperlinks")

        # Save the modified workbook
        logger.info("Saving modified Excel workbook")
        output_excel = io.BytesIO()
        workbook.save(output_excel)
        output_excel.seek(0)

        result = output_excel.getvalue()
        logger.info(f"Excel hyperlink conversion completed successfully: output size={len(result)} bytes")

        return result

    except Exception as e:
        logger.error(f"Error during Excel hyperlink conversion: {e}")
        import traceback
        logger.debug(f"Full traceback: {traceback.format_exc()}")
        logger.warning("Returning original Excel content due to conversion error")

        return excel_content


def convert_html_to_pdf(html_bytes):
    logger.info("Starting HTML to PDF conversion")
    logger.debug(f"HTML content size: {len(html_bytes)} bytes")

    try:
        logger.info("Creating PDF output buffer")
        pdf_output = BytesIO()

        logger.info("Converting HTML to PDF using pisa")
        result = pisa.CreatePDF(src=html_bytes.decode("utf-8"), dest=pdf_output)
        logger.debug(f"Pisa conversion result: err={result.err}")

        if result.err:
            logger.error("PDF conversion failed with pisa error")
            raise Exception("❌ Failed to convert HTML to PDF")

        pdf_content = pdf_output.getvalue()
        logger.info(f"HTML to PDF conversion completed successfully: PDF size={len(pdf_content)} bytes")
        return pdf_content

    except Exception as e:
        logger.error(f"Error during HTML to PDF conversion: {e}")
        raise


def get_report_title_and_logo(filter_customer_type, report_name):
    logger.info(
        f"Getting report title and logo: filter_customer_type={filter_customer_type}, report_name={report_name}")

    # default_logo = "https://s3-eboost.s3.ap-south-1.amazonaws.com/image.png"
    default_logo = "https://s3-eboost.s3.ap-south-1.amazonaws.com/image+(3)+(1).png"
    logger.debug(f"Using default logo: {default_logo}")

    # Transparent 1x1 PNG as base64 data URI - used as placeholder to avoid broken images in Carbone templates
    transparent_placeholder = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
    logger.debug("Using transparent placeholder instead of pioneer logo")

    logger.info("Retrieving pioneer customer profile for logo")
    customer_profile = Tenant.objects.get(schema_name="pioneer")
    pioneer_logo = customer_profile.customer_logo
    logger.debug(f"Pioneer logo retrieved (not used): {pioneer_logo}")

    report_type_names = {
        "EngineHours": "Engine Hours",
        "FuelLevel": "Fuel Level",
        "DailySystemStatus": "Daily System Status",
        "WeeklyEnergyUsage": "Weekly Energy Usage ",
        "DailyVehicleLocation": "Daily Vehicle Location ",
        "DailyAlarmStatus": "Daily Alarm Status ",
        "FuelConsumptionReport": "Fuel Consumption Report",
    }
    logger.debug(f"Report type mappings loaded: {len(report_type_names)} types")

    # Get friendly report type name
    report_type_label = report_type_names.get(report_name, "Report")
    logger.debug(f"Report type label resolved: {report_type_label}")

    if filter_customer_type == "ALL":
        logger.info("Processing ALL customer type - using default configuration")
        title = f"e-Boost All Devices {report_type_label} Report"
        logger.info(f"Generated title for ALL: {title}")
        return title, default_logo, transparent_placeholder

    try:
        logger.info(f"Looking up customer profile: schema_name={filter_customer_type}")
        customer_profile = Tenant.objects.get(schema_name=filter_customer_type)
        customer_name = customer_profile.name
        logger.info(f"Found customer: name={customer_name}")

        # Special case for BC Hydro Daily Vehicle Location
        if (customer_name == "BC Hydro" and report_name == "DailyVehicleLocation"):
            logger.info("Applying special BC Hydro logo for DailyVehicleLocation")
            logo_url = "https://s3-eboost.s3.ap-south-1.amazonaws.com/logo-bchydro.png"
        else:
            logo_url = customer_profile.customer_logo or default_logo
            logger.debug(f"Using customer logo or default: {logo_url}")

        title = f"e-Boost {customer_name} {report_type_label} Report"
        logger.info(f"Generated customer-specific title: {title}")

        if customer_profile.customer_logo:
            logger.debug("Customer has custom logo, using customer logo with transparent placeholder")
            return title, logo_url, default_logo
        else:
            logger.debug("Customer has no custom logo, using default logo with transparent placeholder")
            return title, logo_url, transparent_placeholder

    except Tenant.DoesNotExist:
        logger.error(f"Customer profile not found: schema_name={filter_customer_type}")
        title = f"Customer {report_type_label} Report"
        logger.warning(f"Using fallback title: {title}")
        return title, default_logo


def structure_weekly_payload(        data,
        custom_logo=None,
        schedule=None,
        template_type=None,
        pioneer_logo=None,
        report_name="None",
        titletext="None",
        filter_customer_type="None",
):
    logger.info(
        f"Starting weekly payload structuring: report_name={report_name}, filter_customer_type={filter_customer_type}")
    logger.debug(f"Parameters: template_type={template_type}, titletext={titletext}")
    logger.debug(f"Data input size: {len(data) if data else 0} customer records")

    logger.info("Extracting column headers from schedule")
    column_headers = getattr(schedule, "column_headers", [])
    logger.debug(f"Found {len(column_headers)} column headers")

    allowed_keys = [
        col["headerValue"]
        for col in column_headers
        if "headerValue" in col and col["headerValue"].lower() != "date"
    ]
    header_labels = [
        col["headerText"]
        for col in column_headers
        if "headerText" in col and col["headerText"].lower() != "date"
    ]
    logger.info(f"Processed headers: {len(allowed_keys)} allowed keys, {len(header_labels)} labels")
    logger.debug(f"Allowed keys: {allowed_keys}")
    logger.debug(f"Header labels: {header_labels}")

    current_date = now().strftime("%m-%d-%Y")
    logger.debug(f"Current date: {current_date}")

    reports = []

    # STEP 1: Organize data by site + date
    logger.info("STEP 1: Organizing data by site and date")
    site_date_map = defaultdict(
        lambda: {
            "fuel_level": None,
            "engine_hours": defaultdict(str),
            "site_name": "",
            "site_id": None,
            "customer": "",
        }
    )

    processed_customers = 0
    processed_sites = 0
    processed_equipment = 0
    processed_entries = 0

    for customer_dict in data:
        logger.debug(f"Processing customer dict: {list(customer_dict.keys())}")
        processed_customers += 1

        for customer, sites in customer_dict.items():
            logger.debug(f"Processing customer: {customer} with {len(sites)} sites")

            for site in sites:
                processed_sites += 1
                site_id = site.get("site_id")
                site_name = site.get("site_details", {}).get("name", "")
                equipment_list = site.get("equipment_data", [])
                logger.debug(f"Processing site: {site_name} (ID: {site_id}) with {len(equipment_list)} equipment")

                for equipment in equipment_list:
                    processed_equipment += 1
                    equipment_data = equipment.get("data", [])
                    logger.debug(f"Processing equipment with {len(equipment_data)} data entries")

                    for entry in equipment_data:
                        processed_entries += 1
                        dt = entry.get("value_datetime")
                        if not dt:
                            logger.debug("Skipping entry with no value_datetime")
                            continue
                        date_key = dt[:10]  # just the date part

                        row_key = (customer, site_name, date_key)
                        row = site_date_map[row_key]
                        row["site_name"] = site_name
                        row["site_id"] = site_id
                        row["customer"] = customer

                        if entry["value_name"] == "Fuel Level":
                            row["fuel_level"] = entry.get("value", "")
                            logger.debug(f"Set fuel level for {site_name} on {date_key}: {row['fuel_level']}")
                        elif entry["value_name"] == "Engine Hours":
                            eq_name = entry.get("equipment_name", "--")
                            val = entry.get("value", "--")
                            row["engine_hours"][eq_name] = val
                            logger.debug(f"Set engine hours for {site_name}/{eq_name} on {date_key}: {val}")

    logger.info(
        f"Data organization completed: {processed_customers} customers, {processed_sites} sites, {processed_equipment} equipment, {processed_entries} entries")
    logger.info(f"Created {len(site_date_map)} unique site-date combinations")

    # STEP 2: Flatten into report format
    logger.info("STEP 2: Flattening data into report format")
    report_rows = 0

    for (customer, site_name, date), values in sorted(site_date_map.items()):
        logger.debug(f"Processing site-date combination: {customer}/{site_name}/{date}")

        customer_profile = get_customer_name_from_type(customer)
        if filter_customer_type == "ALL":
            device_name = f"{customer_profile} {site_name}"
            logger.debug(f"ALL mode - device name: {device_name}")
        else:
            device_name = f"{site_name}"
            logger.debug(f"Single customer mode - device name: {device_name}")

        engine_str = ", ".join(
            f"{eq_name}: {val}"
            for eq_name, val in sorted(values["engine_hours"].items())
        )
        logger.debug(f"Engine hours string: {engine_str}")

        row_dict = {
            "date": date,
            "received_date": date,
            "device": device_name,
            # "fuel_level": max(0.0, values.get("Fuel Level", 0.0)),
            # "fuel_level": 0.0 if values.get("Fuel Level") == -1.0 else "",
            "fuel_level": (
                0.0
                if values.get("fuel_level") == -1.0
                else values.get("fuel_level", "--")
            ),
            "engine_hours": engine_str,
            "site_name": site_name,
            "site_id": values["site_id"],
            "unit": site_name,
            "customer": customer,
        }
        logger.debug(f"Created row dict with {len(row_dict)} fields")

        # Apply allowed_keys filtering
        filtered_row = {
            k: v for k, v in row_dict.items() if not allowed_keys or k in allowed_keys
        }
        row_data = [
            filtered_row.get(k, "") for k in allowed_keys if k.lower() != "date"
        ]
        logger.debug(f"Filtered row data: {len(row_data)} values")

        reports.append({"date": date, "sample": [{"data": row_data}]})
        report_rows += 1

    logger.info(f"Report flattening completed: {report_rows} report rows generated")

    logger.info("Generating report timestamp and final payload structure")
    report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
    logger.debug(f"Report timestamp: {report_time}")

    payload = {
        "custom_logo": custom_logo,
        "pioneer_logo": pioneer_logo,
        "report_title": titletext,
        "reportDateTime": report_time,
        "data": {
            "reportDateTime": report_time,
            "headers": header_labels,
            "reports": reports,
        },
    }

    logger.info(f"Weekly payload structuring completed: {len(reports)} reports, {len(header_labels)} headers")
    logger.debug(f"Final payload keys: {list(payload.keys())}")

    return payload


def convert_negative_values(value):
    """Convert -1 or -99 values to 0 if numeric, or 'N/A' if string/other"""
    logger.debug(f"Starting negative value conversion: input_value={value}, input_type={type(value).__name__}")

    if isinstance(value, (int, float)):
        logger.debug(f"Processing numeric value: {value}")
        if value in [-1, -99]:
            logger.debug(f"Converting negative sentinel value {value} to 0")
            return 0
        if value == 'N/A':
            logger.debug("Converting 'N/A' numeric comparison to '--'")
            return '--'
        logger.debug(f"Returning unchanged numeric value: {value}")
        return value

    logger.debug(f"Non-numeric value detected: {value}, returning '--'")
    return '--'


def convert_negative_and_handle_percentage(value):
    """Convert -1 or -99 values to 0 if numeric, or 'N/A' if string/other. For percentage values, return '?' if value is >100 or <-99."""
    logger.debug(
        f"Starting negative value and percentage conversion: input_value={value}, input_type={type(value).__name__}")

    if isinstance(value, (int, float)):
        logger.debug(f"Processing numeric value for percentage handling: {value}")

        if value in [-1, -99]:
            logger.debug(f"Converting negative sentinel value {value} to 0")
            return 0
        if value > 100 or value < -99:  # Handle percentage values
            logger.debug(f"Value {value} outside valid percentage range (>100 or <-99), returning '?'")
            return '?'
        if value == 'N/A':
            logger.debug("Converting 'N/A' numeric comparison to '--'")
            return '--'
        logger.debug(f"Returning valid percentage value: {value}")
        return value

    logger.debug(f"Non-numeric value detected: {value}, returning '--'")
    return '--'


def format_decimal(value, decimal_places=2):
    """Format a numeric value to have exactly decimal_places decimal places"""
    logger.debug(
        f"Starting decimal formatting: input_value={value}, decimal_places={decimal_places}, input_type={type(value).__name__}")

    if isinstance(value, (int, float)):
        logger.debug(f"Processing numeric value for decimal formatting: {value}")

        if value == 0:
            logger.debug("Value is zero, returning '0'")
            return "0"
        if value == 'N/A':
            logger.debug("Converting 'N/A' numeric comparison to '--'")
            return '--'

        formatted_value = f"{value:.{decimal_places}f}"
        logger.debug(f"Formatted numeric value: {value} -> {formatted_value} (decimal_places={decimal_places})")
        return formatted_value

    logger.debug(f"Non-numeric value detected: {value}, returning unchanged")
    return value


def convert_to_na_if_negative(value):
    """Convert -1 or -99 values to 'N/A'"""
    logger.debug(f"Starting negative value to N/A conversion: input_value={value}, input_type={type(value).__name__}")

    if value == -1 or value == -99:
        logger.debug(f"Converting negative sentinel value {value} to '--'")
        return "--"

    logger.debug(f"Value {value} unchanged, not a negative sentinel")
    return value


def structure_FuelConsumption_payload(
        data,
        custom_logo=None,
        schedule=None,
        template_type=None,
        pioneer_logo=None,
        report_name="FuelConsumptionReport",
        titletext="None",
        filter_customer_type=None,
):
    logger.info(f"Starting FuelConsumption payload structuring: report_name={report_name}")
    logger.debug(
        f"Parameters: template_type={template_type}, titletext={titletext}, filter_customer_type={filter_customer_type}")
    logger.debug(f"Data input size: {len(data) if data else 0} records")
    logger.debug(f"Logos provided: custom_logo={custom_logo is not None}, pioneer_logo={pioneer_logo is not None}")

    # Build final payload
    logger.info("FuelConsumption payload structure completed - returning data as-is")
    return data


def structure_payload(
        data,
        custom_logo=None,
        schedule=None,
        template_type=None,
        pioneer_logo=None,
        report_name="None",
        titletext="None",
        filter_customer_type=None,
):
    """Process equipment data and format it into a structured report payload."""
    logger.info(f"Starting payload structuring: report_name={report_name}, filter_customer_type={filter_customer_type}")
    logger.debug(f"Parameters: template_type={template_type}, titletext={titletext}")
    logger.debug(f"Data input size: {len(data) if data else 0} customer records")
    logger.debug(f"Logos provided: custom_logo={custom_logo is not None}, pioneer_logo={pioneer_logo is not None}")

    # Extract column configuration from schedule
    logger.info("Extracting column configuration from schedule")
    column_headers = getattr(schedule, "column_headers", [])
    logger.debug(f"Found {len(column_headers)} column headers in schedule")

    allowed_keys = [
        col["headerValue"]
        for col in column_headers
        if "headerValue" in col and col["headerValue"].lower() != "date"
    ]
    header_labels = [
        col["headerText"]
        for col in column_headers
        if "headerText" in col and col["headerText"].lower() != "date"
    ]
    logger.info(f"Processed headers: {len(allowed_keys)} allowed keys, {len(header_labels)} labels")
    logger.debug(f"Allowed keys: {allowed_keys}")
    logger.debug(f"Header labels: {header_labels}")

    # Initialize report collections
    logger.info("Initializing report collections")
    all_reports = []
    current_date = now().strftime("%m-%d-%Y")
    logger.debug(f"Current date: {current_date}")

    # Process each customer's data
    logger.info("Starting customer data processing")
    processed_customers = 0
    processed_sites = 0
    processed_equipment = 0
    empty_sites = 0
    skipped_equipment = 0

    for customer_dict in data:
        if not isinstance(customer_dict, dict):
            logger.debug("Skipping non-dict customer data")
            continue

        logger.debug(f"Processing customer dict: {list(customer_dict.keys())}")
        processed_customers += 1

        for customer, sites in customer_dict.items():
            if not isinstance(sites, list):
                logger.debug(f"Skipping non-list sites data for customer {customer}")
                continue

            logger.info(f"Processing customer: {customer} with {len(sites)} sites")

            # Process each site
            for site in sites:
                processed_sites += 1
                logger.debug(f"Processing site: {site.get('site_id', 'unknown')}")

                site_info = extract_site_info(site)
                logger.debug(f"Extracted site info: {site_info}")

                equipment_list = site.get("equipment_data", [])
                logger.debug(f"Found {len(equipment_list)} equipment for site")

                if not equipment_list:
                    logger.debug("No equipment found, creating empty report")
                    # Create empty report for sites without equipment
                    empty_report = create_empty_report(
                        customer, site_info, allowed_keys, current_date, report_name
                    )
                    all_reports.append(empty_report)
                    empty_sites += 1
                    logger.debug("Empty report created and added")
                    continue

                # Process each equipment
                logger.debug(f"Adding BCH fuel data for customer {customer}")
                add_bch_fuel_to_gen01(customer, equipment_list, report_name)

                for equipment in equipment_list:
                    processed_equipment += 1
                    equipment_id = equipment.get("equipment_id", "unknown")
                    logger.debug(f"Processing equipment: {equipment_id}")

                    # Skip bchydro equipment without BCH-Fuel source
                    if should_skip_equipment(customer, equipment, report_name):
                        logger.debug(f"Skipping equipment {equipment_id} based on skip criteria")
                        skipped_equipment += 1
                        continue

                    # Extract equipment data
                    logger.debug(f"Extracting data for equipment {equipment_id}")
                    equipment_data = process_equipment_data(equipment)
                    logger.debug(
                        f"Equipment data extracted: {len(equipment_data) if equipment_data else 0} data points")

                    # Create device names
                    logger.debug(f"Creating device names for equipment {equipment_id}")
                    device_names = create_device_names(
                        customer,
                        site_info,
                        equipment_data,
                        report_name,
                        filter_customer_type,
                    )
                    logger.debug(f"Device names created: {device_names}")

                    # Build final report
                    logger.debug(f"Building report for equipment {equipment_id}")
                    report = build_equipment_report(
                        customer,
                        site_info,
                        equipment_data,
                        device_names,
                        allowed_keys,
                        current_date,
                        report_name,
                    )
                    all_reports.append(report)
                    logger.debug(f"Equipment report built and added to collection")

    logger.info(
        f"Customer data processing completed: {processed_customers} customers, {processed_sites} sites, {processed_equipment} equipment")
    logger.info(
        f"Processing summary: {empty_sites} empty sites, {skipped_equipment} skipped equipment, {len(all_reports)} total reports")

    # Handle DailyAlarmStatus report type
    if report_name == "DailyAlarmStatus":
        logger.info("Processing DailyAlarmStatus specific filtering")
        original_count = len(all_reports)
        all_reports = process_daily_alarm_status(all_reports)
        logger.info(f"DailyAlarmStatus filtering completed: {original_count} -> {len(all_reports)} reports")

    logger.info("Sorting and grouping reports")
    sorted_reports = sorted(
        all_reports, key=lambda x: x["values"].get("device", "")
    )
    logger.debug(f"Reports sorted by device name: {len(sorted_reports)} reports")

    grouped_reports = group_reports_by_date(sorted_reports, allowed_keys)
    logger.info(f"Reports grouped by date: {len(grouped_reports)} groups")

    # Build final payload
    logger.info("Building final payload structure")
    final_payload = build_final_payload(
        custom_logo, pioneer_logo, titletext, header_labels, grouped_reports
    )
    logger.info(f"Payload structuring completed: {len(grouped_reports)} report groups, {len(header_labels)} headers")

    return final_payload


def process_daily_alarm_status(all_reports):
    """
    Process daily alarm status reports to filter out entries without any 'ON' values.

    Args:
        all_reports: List of report dictionaries

    Returns:
        List of filtered reports that have at least one 'ON' value
    """
    logger.info(f"Starting DailyAlarmStatus processing: {len(all_reports)} reports to filter")

    filtered_reports = []
    reports_with_on_values = 0
    reports_without_on_values = 0

    for report_index, report in enumerate(all_reports):
        logger.debug(f"Processing report {report_index + 1}/{len(all_reports)}")

        values = report.get("values", {})
        device_name = values.get("device", "unknown")
        logger.debug(f"Checking report for device: {device_name}")

        # Check if any value (except 'device' and 'date') is 'ON'
        has_on_value = False
        on_values_found = []

        for key, value in values.items():
            if key not in ['device', 'date'] and value == 'ON':
                has_on_value = True
                on_values_found.append(key)

        logger.debug(f"Device {device_name}: found {len(on_values_found)} 'ON' values: {on_values_found}")

        if has_on_value:
            filtered_reports.append(report)
            reports_with_on_values += 1
            logger.debug(f"Report for device {device_name} included (has ON values)")
        else:
            reports_without_on_values += 1
            logger.debug(f"Report for device {device_name} filtered out (no ON values)")

    logger.info(
        f"DailyAlarmStatus filtering completed: {reports_with_on_values} reports included, {reports_without_on_values} reports filtered out")
    logger.info(f"Final filtered report count: {len(filtered_reports)} reports")

    return filtered_reports


def extract_site_info(site):
    """Extract site information from site data."""
    logger.debug(f"Starting site info extraction: site_id={site.get('site_id', 'unknown')}")

    site_details = site.get("site_details", {})
    logger.debug(f"Site details found: {len(site_details) if site_details else 0} fields")

    bp_siteinfo = (
        site_details.get("bp_siteinfo", {})
        if isinstance(site_details.get("bp_siteinfo"), dict)
        else {}
    )
    logger.debug(
        f"BP site info extracted: is_dict={isinstance(site_details.get('bp_siteinfo'), dict)}, fields={len(bp_siteinfo)}")

    site_info = {
        "site_id": site.get("site_id"),
        "site_name": site_details.get("name", ""),
        "bp_siteinfo_name": bp_siteinfo.get("sitename", ""),
    }

    logger.debug(
        f"Site info extraction completed: site_id={site_info['site_id']}, site_name='{site_info['site_name']}', bp_siteinfo_name='{site_info['bp_siteinfo_name']}'")

    return site_info


def should_skip_equipment(customer, equipment, report_name):
    """Check if equipment should be skipped for bchydro fuel level reports."""
    equipment_id = equipment.get("equipment_id", "unknown")
    logger.debug(
        f"Checking equipment skip criteria: customer={customer}, equipment_id={equipment_id}, report_name={report_name}")

    if customer.lower() == "bchydro":
        logger.debug("Processing BC Hydro customer - applying specific skip rules")

        # Skip EV chargers for any report
        has_ev_charger = any(
            entry.get("equipment_name") in ["EV_Charger", "EV Charger"]
            for entry in equipment.get("data", [])
        )
        logger.debug(f"EV charger check: has_ev_charger={has_ev_charger}")

        if has_ev_charger:
            logger.info(f"Skipping equipment {equipment_id} - EV charger detected")
            return True

        # Skip if no BCH-Fuel source (only for FuelLevel report)
        if report_name == "FuelLevel":
            logger.debug("Processing FuelLevel report - checking for BCH-Fuel source")
            has_bch_fuel = any(
                entry.get("source_id") == "BCH-Fuel"
                for entry in equipment.get("data", [])
            )
            logger.debug(f"BCH-Fuel source check for FuelLevel: has_bch_fuel={has_bch_fuel}")

            if not has_bch_fuel:
                logger.info(f"Skipping equipment {equipment_id} - no BCH-Fuel source for FuelLevel report")
            return not has_bch_fuel

        # For WeeklyEnergyUsage and DailySystemStatus
        if report_name in ["WeeklyEnergyUsage", "DailySystemStatus"]:
            logger.debug(f"Processing {report_name} report - checking BCH-Fuel equipment handling")

            # Check if equipment has BCH-Fuel entries
            has_bch_fuel = any(
                entry.get("source_id") == "BCH-Fuel"
                for entry in equipment.get("data", [])
            )
            logger.debug(f"BCH-Fuel source check for {report_name}: has_bch_fuel={has_bch_fuel}")

            if has_bch_fuel:
                # Skip BCH-Fuel equipment (will be handled separately)
                logger.info(f"Skipping equipment {equipment_id} - BCH-Fuel equipment will be handled separately")
                return True

            # Don't skip non-BCH-Fuel equipment
            logger.debug(f"Including equipment {equipment_id} - non-BCH-Fuel equipment for {report_name}")
            return False

    logger.debug(f"No skip criteria met for equipment {equipment_id} - including in report")
    return False


def add_bch_fuel_to_gen01(customer, equipment_list, report_name):
    """Add BCH-Fuel data to existing Gen_01 equipment."""
    logger.info(f"Starting BCH-Fuel to Gen_01 addition: customer={customer}, report_name={report_name}")
    logger.debug(f"Equipment list size: {len(equipment_list) if equipment_list else 0}")

    if customer.lower() != "bchydro" or report_name not in ["WeeklyEnergyUsage", "DailySystemStatus"]:
        logger.debug(f"Skipping BCH-Fuel processing - customer={customer.lower()}, report_name={report_name}")
        return

    logger.info("Processing BC Hydro customer for WeeklyEnergyUsage/DailySystemStatus - collecting BCH-Fuel data")

    # Collect BCH-Fuel data by site
    bch_fuel_data_by_site = {}
    bch_fuel_equipment_count = 0
    fuel_level_entries_found = 0

    for equipment_index, equipment in enumerate(equipment_list):
        equipment_id = equipment.get("equipment_id", "unknown")
        logger.debug(f"Processing equipment {equipment_index + 1}/{len(equipment_list)}: {equipment_id}")

        has_bch_fuel = any(
            entry.get("source_id") == "BCH-Fuel"
            for entry in equipment.get("data", [])
        )
        logger.debug(f"Equipment {equipment_id} has BCH-Fuel: {has_bch_fuel}")

        if has_bch_fuel:
            bch_fuel_equipment_count += 1
            site = equipment.get("data", [{}])[0].get("site")  # Get site from first data entry
            logger.debug(f"BCH-Fuel equipment {equipment_id} belongs to site: {site}")

            fuel_level_entries = [
                entry for entry in equipment.get("data", [])
                if (entry.get("source_id") == "BCH-Fuel" and
                    entry.get("value_name") == "Fuel Level")
            ]
            logger.debug(f"Found {len(fuel_level_entries)} fuel level entries for equipment {equipment_id}")

            if fuel_level_entries:
                fuel_level_entries_found += len(fuel_level_entries)

                if site not in bch_fuel_data_by_site:
                    bch_fuel_data_by_site[site] = []
                    logger.debug(f"Initialized BCH-Fuel data collection for site: {site}")

                # Transform entries for Gen_01
                logger.debug(f"Transforming {len(fuel_level_entries)} entries for Gen_01")
                for entry_index, entry in enumerate(fuel_level_entries):
                    new_entry = entry.copy()
                    new_entry["equipment_name"] = "Gen_01"
                    new_entry["source_id"] = "bluepillar"
                    new_entry["equipment_id"] = None  # Will be updated when added to Gen_01
                    bch_fuel_data_by_site[site].append(new_entry)
                    logger.debug(
                        f"Transformed entry {entry_index + 1}: value={entry.get('value', 'unknown')}, datetime={entry.get('value_datetime', 'unknown')}")

    logger.info(
        f"BCH-Fuel data collection completed: {bch_fuel_equipment_count} BCH-Fuel equipment, {fuel_level_entries_found} fuel level entries")
    logger.info(f"BCH-Fuel data organized by {len(bch_fuel_data_by_site)} sites: {list(bch_fuel_data_by_site.keys())}")

    # Add to existing Gen_01 equipment
    logger.info("Starting Gen_01 equipment identification and data addition")
    gen01_equipment_found = 0
    data_additions = 0

    for equipment_index, equipment in enumerate(equipment_list):
        equipment_id = equipment.get("equipment_id", "unknown")
        logger.debug(f"Checking equipment {equipment_index + 1}/{len(equipment_list)} for Gen_01: {equipment_id}")

        # Check if this is Gen_01 by looking at the data entries
        is_gen01 = any(
            entry.get("equipment_name") == "Gen_01"
            for entry in equipment.get("data", [])
        )
        logger.debug(f"Equipment {equipment_id} is Gen_01: {is_gen01}")

        if is_gen01:
            gen01_equipment_found += 1
            site = equipment.get("data", [{}])[0].get("site")
            logger.info(f"Found Gen_01 equipment {equipment_id} at site: {site}")

            if site in bch_fuel_data_by_site:
                logger.info(f"Adding BCH-Fuel data to Gen_01 equipment {equipment_id}")

                # Update equipment_id to match Gen_01's equipment_id
                entries_to_add = len(bch_fuel_data_by_site[site])
                for entry in bch_fuel_data_by_site[site]:
                    entry["equipment_id"] = equipment.get("equipment_id")
                logger.debug(f"Updated equipment_id for {entries_to_add} entries to {equipment.get('equipment_id')}")

                # Add the transformed entries to Gen_01's data
                original_data_count = len(equipment["data"])
                equipment["data"].extend(bch_fuel_data_by_site[site])
                new_data_count = len(equipment["data"])
                data_additions += entries_to_add

                logger.info(f"Successfully added {entries_to_add} BCH-Fuel entries to Gen_01 equipment {equipment_id}")
                logger.debug(f"Equipment {equipment_id} data count: {original_data_count} -> {new_data_count}")
            else:
                logger.debug(f"No BCH-Fuel data available for Gen_01 equipment {equipment_id} at site {site}")

    logger.info(
        f"BCH-Fuel to Gen_01 addition completed: {gen01_equipment_found} Gen_01 equipment found, {data_additions} total data entries added")


def process_equipment_data(equipment):
    """Extract and process data from equipment entries."""
    equipment_id = equipment.get("equipment_id", "unknown")
    logger.info(f"Starting equipment data processing: equipment_id={equipment_id}")

    equipment_data = {
        "equipment_id": equipment.get("equipment_id"),
        "equipment_name": "N/A",
        "received_date": "N/A",
        # Initialize all metrics
        "engine_hours": "N/A",
        "running": "N/A",
        "fuel_level": "N/A",
        "coolant_temp": "N/A",
        "pv_gen_watt": "N/A",
        "solar_battery_soc": "N/A",
        "solar_battery_voltage": "N/A",
        "generator_battery_voltage": "N/A",
        "current_load_watt": "N/A",
        "battery_state": "N/A",
        "last_service_hours": "N/A",
        "supplying_load": "N/A",
        "current_location": "N/A",
        "movement": "N/A",
        # Initialize all alarms to N/A
        "common_alarm": "N/A",
        "battery_charge_alarm": "N/A",
        "warning_alarm": "N/A",
        "shutdown_alarm": "N/A",
        "system_not_ready": "N/A",
        "emergency_stop": "N/A",
        "high_engine_temp": "N/A",
        "low_coolant_temp": "N/A",
        "not_in_auto": "N/A",
        "overcrank": "N/A",
        "overspeed": "N/A",
        "high_battery_volts": "N/A",
        "low_battery_volts": "N/A",
        "low_coolant_level": "N/A",
        "oil_pressure_low": "N/A",
        "pre_high_engine_temp": "N/A",
        "pre_low_oil_pressure": "N/A",
    }
    logger.debug(f"Initialized equipment data structure with {len(equipment_data)} fields")

    # Process each data entry
    data_entries = equipment.get("data", [])
    logger.info(f"Processing {len(data_entries)} data entries for equipment {equipment_id}")

    processed_entries = 0
    alarm_entries = 0
    metric_entries = 0
    metadata_updates = 0

    for entry_index, entry in enumerate(data_entries):
        logger.debug(f"Processing data entry {entry_index + 1}/{len(data_entries)}")

        raw_value = entry.get("value", "")
        value_name = entry.get("value_name")
        logger.debug(f"Entry data: value_name='{value_name}', raw_value={raw_value}")

        processed_entries += 1

        # Update metadata
        if entry.get("value_datetime"):
            equipment_data["received_date"] = entry["value_datetime"]
            logger.debug(f"Updated received_date: {entry['value_datetime']}")
            metadata_updates += 1
        if entry.get("equipment_name"):
            equipment_data["equipment_name"] = entry["equipment_name"]
            logger.debug(f"Updated equipment_name: {entry['equipment_name']}")
            metadata_updates += 1

        # Process each value type
        if value_name == "Engine Hours":
            logger.debug(f"Processing Engine Hours: raw_value={raw_value}")
            raw_value = convert_negative_values(raw_value)
            # Ensure we always format to 2 decimal places
            if isinstance(raw_value, (int, float)):
                equipment_data["engine_hours"] = format_decimal(raw_value)
                logger.debug(f"Formatted Engine Hours: {equipment_data['engine_hours']}")
            else:
                equipment_data["engine_hours"] = raw_value
                logger.debug(f"Non-numeric Engine Hours: {equipment_data['engine_hours']}")
            metric_entries += 1

        elif value_name == "Running":
            logger.debug(f"Processing Running: raw_value={raw_value}")
            equipment_data["running"] = convert_negative_values(raw_value)
            logger.debug(f"Processed Running: {equipment_data['running']}")
            metric_entries += 1

        elif value_name == "Fuel Level":
            logger.debug(f"Processing Fuel Level: raw_value={raw_value}")
            equipment_data["fuel_level"] = convert_negative_and_handle_percentage(raw_value)
            logger.debug(f"Processed Fuel Level: {equipment_data['fuel_level']}")
            metric_entries += 1

        elif value_name == "Coolant Temp":
            logger.debug(f"Processing Coolant Temp: raw_value={raw_value}")
            equipment_data["coolant_temp"] = convert_negative_values(raw_value)
            logger.debug(f"Processed Coolant Temp: {equipment_data['coolant_temp']}")
            metric_entries += 1

        elif value_name == "Supplying Load":
            logger.debug(f"Processing Supplying Load: raw_value={raw_value}")
            equipment_data["supplying_load"] = convert_negative_values(raw_value)
            logger.debug(f"Processed Supplying Load: {equipment_data['supplying_load']}")
            metric_entries += 1

        elif value_name == "Battery Voltage":
            logger.debug(f"Processing Battery Voltage: raw_value={raw_value}")
            equipment_data["generator_battery_voltage"] = convert_negative_values(raw_value)
            logger.debug(f"Processed Battery Voltage: {equipment_data['generator_battery_voltage']}")
            metric_entries += 1

        elif value_name == "Current Location":
            logger.debug(f"Processing Current Location: raw_value={raw_value}")
            equipment_data["current_location"] = convert_to_na_if_negative(raw_value)
            logger.debug(f"Processed Current Location: {equipment_data['current_location']}")
            metric_entries += 1

        elif value_name == "Movement":
            logger.debug(f"Processing Movement: raw_value={raw_value}")
            equipment_data["movement"] = convert_to_na_if_negative(raw_value)
            logger.debug(f"Processed Movement: {equipment_data['movement']}")
            metric_entries += 1

        # Process alarm values
        elif value_name in [
            "Common Alarm",
            "Battery Charge Alarm",
            "Warning Alarm",
            "Shutdown Alarm",
            "System Not Ready",
            "Emergency Stop",
            "High engine Temp",
            "Low Coolant Temp",
            "Not in Auto",
            "Over Crank",
            "Over Speed",
            "High Battery Volts",
            "Low Battery Volts",
            "Low Coolant Level",
            "Oil Pressure Low",
            "Pre High Engine Temp",
            "Pre Low Oil Pressure",
        ]:
            logger.debug(f"Processing alarm: {value_name}, raw_value={raw_value}")
            alarm_key = convert_alarm_name_to_key(value_name)
            equipment_data[alarm_key] = convert_negative_values(raw_value)
            logger.debug(f"Processed alarm {value_name} -> {alarm_key}: {equipment_data[alarm_key]}")
            alarm_entries += 1
        else:
            logger.debug(f"Unrecognized value_name: {value_name}, skipping processing")

    logger.info(f"Equipment data processing completed for {equipment_id}")
    logger.info(
        f"Processing summary: {processed_entries} entries processed, {metric_entries} metrics, {alarm_entries} alarms, {metadata_updates} metadata updates")
    logger.debug(
        f"Final equipment_name: {equipment_data['equipment_name']}, received_date: {equipment_data['received_date']}")

    return equipment_data


def convert_alarm_name_to_key(value_name):
    """Convert alarm value_name to equipment_data key."""
    logger.debug(f"Converting alarm name to key: input='{value_name}'")

    alarm_mapping = {
        "Common Alarm": "common_alarm",
        "Battery Charge Alarm": "battery_charge_alarm",
        "Warning Alarm": "warning_alarm",
        "Shutdown Alarm": "shutdown_alarm",
        "System Not Ready": "system_not_ready",
        "Emergency Stop": "emergency_stop",
        "High engine Temp": "high_engine_temp",
        "Low Coolant Temp": "low_coolant_temp",
        "Not in Auto": "not_in_auto",
        "Over Crank": "overcrank",
        "Over Speed": "overspeed",
        "High Battery Volts": "high_battery_volts",
        "Low Battery Volts": "low_battery_volts",
        "Low Coolant Level": "low_coolant_level",
        "Oil Pressure Low": "oil_pressure_low",
        "Pre High Engine Temp": "pre_high_engine_temp",
        "Pre Low Oil Pressure": "pre_low_oil_pressure",
    }

    if value_name in alarm_mapping:
        result = alarm_mapping[value_name]
        logger.debug(f"Alarm name mapped: '{value_name}' -> '{result}'")
    else:
        result = value_name.lower().replace(" ", "_")
        logger.debug(f"Alarm name converted using fallback: '{value_name}' -> '{result}'")

    return result


# def create_device_names(customer, site_info, equipment_data, report_name):
#     """Create device names based on customer and report type."""
#     site_name = site_info["site_name"]
#     equipment_name = equipment_data["equipment_name"]


#     return {
#         "device": (
#             f"{customer} {site_name}"
#             if report_name == "FuelLevel"
#             else f"{customer} {site_name} {equipment_name}"
#         ),
#         "fuel_device_name": f"{customer} {site_name}",
#         "bchydro_sitename": (
#             f"{site_name} {equipment_name}"
#             if customer.lower() == "bchydro"
#             else site_name
#         ),
#     }

def get_customer_name_from_type(filter_customer_type):
    """Get customer name from Tenant model using filter_customer_type as schema_name."""
    logger.info(f"Looking up customer name: filter_customer_type='{filter_customer_type}'")

    try:
        logger.debug(f"Querying Tenant model with schema_name='{filter_customer_type}'")
        customer_profile = Tenant.objects.get(schema_name=filter_customer_type)
        customer_name = customer_profile.name
        logger.info(f"Customer lookup successful: schema_name='{filter_customer_type}' -> name='{customer_name}'")
        return customer_name
    except Tenant.DoesNotExist:
        logger.warning(
            f"Customer not found in Tenant model: schema_name='{filter_customer_type}', returning filter_customer_type as fallback")
        return filter_customer_type  # Return the type itself if customer not found


def create_device_names(
        customer, site_info, equipment_data, report_name, filter_customer_type
):
    """Create device names based on customer and report type."""
    logger.info(
        f"Creating device names: customer={customer}, report_name={report_name}, filter_customer_type={filter_customer_type}")

    site_name = site_info["site_name"]
    equipment_name = equipment_data["equipment_name"]
    logger.debug(f"Site and equipment info: site_name='{site_name}', equipment_name='{equipment_name}'")

    logger.info(f"Getting customer name from type: {customer}")
    customer_name = get_customer_name_from_type(customer)
    logger.debug(f"Customer name resolved: '{customer}' -> '{customer_name}'")

    if filter_customer_type == "ALL":
        logger.info("Processing ALL customer type - including customer name in device names")

        if report_name == "FuelLevel":
            device_name = f"{customer_name} {site_name}"
            logger.debug(f"FuelLevel report device name: '{device_name}'")
        else:
            device_name = f"{customer_name} {site_name} {equipment_name}"
            logger.debug(f"Non-FuelLevel report device name: '{device_name}'")

        fuel_device_name = f"{customer_name} {site_name}"
        logger.debug(f"Fuel device name: '{fuel_device_name}'")

        if customer.lower() == "bchydro":
            bchydro_sitename = f"{site_name} {equipment_name}"
            logger.debug(f"BC Hydro sitename (with equipment): '{bchydro_sitename}'")
        else:
            bchydro_sitename = site_name
            logger.debug(f"Non-BC Hydro sitename: '{bchydro_sitename}'")

        device_names = {
            "device": device_name,
            "fuel_device_name": fuel_device_name,
            "bchydro_sitename": bchydro_sitename,
        }
        logger.info(
            f"ALL customer type device names created: device='{device_names['device']}', fuel_device_name='{device_names['fuel_device_name']}', bchydro_sitename='{device_names['bchydro_sitename']}'")

    else:
        logger.info("Processing specific customer type - excluding customer name from device names")

        if report_name == "FuelLevel":
            device_name = f"{site_name}"
            logger.debug(f"FuelLevel report device name: '{device_name}'")
        else:
            device_name = f"{site_name} {equipment_name}"
            logger.debug(f"Non-FuelLevel report device name: '{device_name}'")

        fuel_device_name = f"{site_name}"
        logger.debug(f"Fuel device name: '{fuel_device_name}'")

        if customer.lower() == "bchydro":
            bchydro_sitename = f"{site_name} {equipment_name}"
            logger.debug(f"BC Hydro sitename (with equipment): '{bchydro_sitename}'")
        else:
            bchydro_sitename = site_name
            logger.debug(f"Non-BC Hydro sitename: '{bchydro_sitename}'")

        device_names = {
            "device": device_name,
            "fuel_device_name": fuel_device_name,
            "bchydro_sitename": bchydro_sitename,
        }
        logger.info(
            f"Specific customer type device names created: device='{device_names['device']}', fuel_device_name='{device_names['fuel_device_name']}', bchydro_sitename='{device_names['bchydro_sitename']}'")

    logger.info(f"Device name creation completed for customer={customer}, report_name={report_name}")
    return device_names


def convert_binary_status(value):
    """Convert 0/1 values to OFF/ON, preserve N/A, default to N/A."""
    logger.debug(f"Starting binary status conversion: input_value={value}, input_type={type(value).__name__}")

    if value == 0 or value == 0.0:
        logger.debug(f"Converting numeric zero ({value}) to 'OFF'")
        return "OFF"
    elif value == 1 or value == 1.0:
        logger.debug(f"Converting numeric one ({value}) to 'ON'")
        return "ON"
    elif value == "N/A":
        logger.debug("Converting 'N/A' string to '--'")
        return "--"
    else:
        logger.debug(f"Value {value} doesn't match conversion criteria, returning '--'")
        return "--"


def convert_binary_without_NA(value):
    """Convert 0/1 values to OFF/ON, preserve N/A, default to N/A."""
    logger.debug(f"Starting binary conversion without N/A: input_value={value}, input_type={type(value).__name__}")

    if value == 0 or value == 0.0:
        logger.debug(f"Converting numeric zero ({value}) to 'OFF'")
        return "OFF"
    elif value == 1 or value == 1.0:
        logger.debug(f"Converting numeric one ({value}) to 'ON'")
        return "ON"
    elif value == "N/A":
        logger.debug("Converting 'N/A' string to empty string")
        return ""
    else:
        logger.debug(f"Value {value} doesn't match conversion criteria, returning empty string")
        return ""


def process_fuel_level(fuel_level):
    """Process fuel level with special negative value handling."""
    logger.debug(f"Starting fuel level processing: input_value={fuel_level}, input_type={type(fuel_level).__name__}")

    if fuel_level != "" and fuel_level is not None:
        logger.debug(f"Fuel level is not empty/None, processing value: {fuel_level}")

        try:
            float_value = float(fuel_level)
            logger.debug(f"Successfully converted to float: {float_value}")

            if float_value < 0:
                logger.debug(f"Negative fuel level detected ({float_value}), returning 0.0")
                return 0.0
            else:
                logger.debug(f"Positive fuel level ({float_value}), continuing processing")

        except (ValueError, TypeError) as e:
            logger.debug(f"Failed to convert fuel_level to float: {e}, continuing with original value")
            pass

        if fuel_level in ["", None, "N/A"]:
            logger.debug("Fuel level is empty/None/N/A, setting to '--'")
            level = '--'
        else:
            logger.debug(f"Using original fuel level value: {fuel_level}")
            level = fuel_level
    else:
        logger.debug("Fuel level is empty or None, no processing needed")
        level = fuel_level

    logger.debug(f"Fuel level processing completed: {fuel_level} -> {level}")
    return level


def convert_NA_to_dash(value):
    logger.debug(f"Starting N/A to dash conversion: input_value={value}, input_type={type(value).__name__}")

    if value in ["", None, "N/A"]:
        logger.debug(f"Converting N/A-like value ({value}) to '--'")
        return "--"

    logger.debug(f"Value {value} not N/A-like, returning unchanged")
    return value


def build_equipment_report(
        customer,
        site_info,
        equipment_data,
        device_names,
        allowed_keys,
        current_date,
        report_name,
):
    """Build the final equipment report."""
    logger.info(f"Building equipment report: customer={customer}, report_name={report_name}")
    logger.debug(f"Device names: {device_names}")
    logger.debug(f"Allowed keys count: {len(allowed_keys) if allowed_keys else 0}")
    logger.debug(f"Equipment ID: {equipment_data.get('equipment_id', 'unknown')}")

    logger.info("Creating comprehensive report structure with all fields")
    report = {
        "received_date": equipment_data["received_date"],
        "customer": customer,
        "device": device_names["device"],
        "fuel_device_name": device_names["fuel_device_name"],
        "engine_hours": convert_NA_to_dash(equipment_data["engine_hours"]),
        "site_id": site_info["site_id"],
        "site_name": site_info["site_name"],
        "unit": site_info["site_name"],
        "current_location": convert_NA_to_dash(equipment_data["current_location"]),
        "movement": convert_NA_to_dash(equipment_data["movement"]),
        "bchydroSitename": device_names["bchydro_sitename"],
        "equipment_id": equipment_data["equipment_id"],
        "running": convert_binary_status(equipment_data["running"]),
        "bp_siteName": site_info["bp_siteinfo_name"],
        "fuel_level": process_fuel_level(equipment_data["fuel_level"]),
        "solar_battery_soc": equipment_data["solar_battery_soc"],
        "solar_battery_voltage": equipment_data["solar_battery_voltage"],
        "generator_battery_voltage": convert_NA_to_dash(equipment_data["generator_battery_voltage"]),
        "current_load_watt": equipment_data["current_load_watt"],
        "battery_state": equipment_data["battery_state"],
        "pv_gen_watt": equipment_data["pv_gen_watt"],
        "coolant_temp": convert_NA_to_dash(equipment_data["coolant_temp"]),
        "last_service_hours": equipment_data["last_service_hours"],
        "supplying_load": convert_binary_status(equipment_data["supplying_load"]),
        # All alarm statuses
        "common_alarm": convert_binary_without_NA(equipment_data["common_alarm"]),
        "battery_charge_alarm": convert_binary_without_NA(
            equipment_data["battery_charge_alarm"]
        ),
        "warning_alarm": convert_binary_without_NA(equipment_data["warning_alarm"]),
        "shutdown_alarm": convert_binary_without_NA(equipment_data["shutdown_alarm"]),
        "system_not_ready": convert_binary_without_NA(
            equipment_data["system_not_ready"]
        ),
        "emergency_stop": convert_binary_without_NA(equipment_data["emergency_stop"]),
        "high_engine_temp": convert_binary_without_NA(
            equipment_data["high_engine_temp"]
        ),
        "low_coolant_temp": convert_binary_without_NA(
            equipment_data["low_coolant_temp"]
        ),
        "not_in_auto": convert_binary_without_NA(equipment_data["not_in_auto"]),
        "overcrank": convert_binary_without_NA(equipment_data["overcrank"]),
        "overspeed": convert_binary_without_NA(equipment_data["overspeed"]),
        "high_battery_volts": convert_binary_without_NA(
            equipment_data["high_battery_volts"]
        ),
        "low_battery_volts": convert_binary_without_NA(
            equipment_data["low_battery_volts"]
        ),
        "low_coolant_level": convert_binary_without_NA(
            equipment_data["low_coolant_level"]
        ),
        "oil_pressure_low": convert_binary_without_NA(
            equipment_data["oil_pressure_low"]
        ),
        "pre_high_engine_temp": convert_binary_without_NA(
            equipment_data["pre_high_engine_temp"]
        ),
        "pre_low_oil_pressure": convert_binary_without_NA(
            equipment_data["pre_low_oil_pressure"]
        ),
    }
    logger.info(f"Report structure created with {len(report)} total fields")
    logger.debug(
        f"Key report values: device='{report['device']}', engine_hours={report['engine_hours']}, fuel_level={report['fuel_level']}")

    # Filter by allowed keys and add date
    logger.info("Applying allowed keys filtering to report")
    filtered = {
        k: v for k, v in report.items() if not allowed_keys or k in allowed_keys
    }
    logger.info(f"Filtering completed: {len(report)} -> {len(filtered)} fields")
    logger.debug(f"Filtered report keys: {list(filtered.keys())}")

    if report_name != "WeeklyEnergyUsage":
        logger.debug(f"Adding current date to report (not WeeklyEnergyUsage): {current_date}")
        filtered["date"] = current_date
    else:
        logger.debug("Skipping date addition for WeeklyEnergyUsage report")

    final_report = {"values": filtered}
    logger.info(f"Equipment report building completed: {len(filtered)} final fields")

    return final_report


def create_empty_report(customer, site_info, allowed_keys, current_date, report_name):
    """Create an empty report for sites without equipment."""
    logger.info(
        f"Creating empty report: customer={customer}, site_id={site_info.get('site_id', 'unknown')}, report_name={report_name}")
    logger.debug(
        f"Site info: site_name='{site_info.get('site_name', 'unknown')}', bp_siteinfo_name='{site_info.get('bp_siteinfo_name', 'unknown')}'")
    logger.debug(f"Allowed keys count: {len(allowed_keys) if allowed_keys else 0}")

    logger.info("Creating default report structure with '--' values for empty site")
    report = {
        "customer": customer,
        "fuel_device_name": f"{customer} {site_info['site_name']}",
        "device": f"{customer} {site_info['site_name']}",
        "engine_hours": "--",
        "site_id": site_info["site_id"],
        "site_name": site_info["site_name"],
        "unit": site_info["site_name"],
        "current_location": "--",
        "movement": "--",
        "bchydroSitename": site_info["site_name"],
        "equipment_id": "",
        "Running": "--",
        "bp_siteName": site_info["bp_siteinfo_name"],
        "fuel_level": "--",
        "solar_battery_soc": "--",
        "solar_battery_voltage": "--",
        "generator_battery_voltage": "--",
        "current_load_watt": "--",
        "battery_state": "--",
        "pv_gen_watt": "--",
        "coolant_temp": "--",
        "last_service_hours": "--",
        "supplying_load": "--",
        # All alarms default to N/A for empty reports
        "common_alarm": "--",
        "battery_charge_alarm": "--",
        "warning_alarm": "--",
        "shutdown_alarm": "--",
        "system_not_ready": "--",
        "emergency_stop": "--",
        "high_engine_temp": "--",
        "low_coolant_temp": "--",
        "not_in_auto": "--",
        "overcrank": "--",
        "overspeed": "--",
        "high_battery_volts": "--",
        "low_battery_volts": "--",
        "low_coolant_level": "--",
        "oil_pressure_low": "--",
        "pre_high_engine_temp": "--",
        "pre_low_oil_pressure": "--",
    }
    logger.info(f"Empty report structure created with {len(report)} default fields")
    logger.debug(
        f"Device names: fuel_device_name='{report['fuel_device_name']}', device='{report['device']}', bchydroSitename='{report['bchydroSitename']}'")

    logger.info("Applying allowed keys filtering to empty report")
    filtered = {
        k: v for k, v in report.items() if not allowed_keys or k in allowed_keys
    }
    logger.info(f"Empty report filtering completed: {len(report)} -> {len(filtered)} fields")
    logger.debug(f"Filtered empty report keys: {list(filtered.keys())}")

    if report_name != "WeeklyEnergyUsage":
        logger.debug(f"Adding current date to empty report (not WeeklyEnergyUsage): {current_date}")
        filtered["date"] = current_date
    else:
        logger.debug("Skipping date addition for WeeklyEnergyUsage empty report")

    final_empty_report = {"values": filtered}
    logger.info(
        f"Empty report creation completed: {len(filtered)} final fields for site {site_info.get('site_name', 'unknown')}")

    return final_empty_report


def group_reports_by_date(sorted_reports, allowed_keys):
    """Group reports by date for final output."""
    logger.info(f"Starting report grouping by date: {len(sorted_reports)} reports to group")
    logger.debug(f"Allowed keys for grouping: {allowed_keys}")
    logger.debug(f"Allowed keys count: {len(allowed_keys) if allowed_keys else 0}")

    grouped = defaultdict(list)
    processed_reports = 0
    unique_dates = set()

    for report_index, report in enumerate(sorted_reports):
        logger.debug(f"Processing report {report_index + 1}/{len(sorted_reports)}")

        val_dict = report["values"]
        date = val_dict.get("date")
        logger.debug(f"Report date: {date}")

        if date:
            unique_dates.add(date)

        row_data = [
            val_dict.get(key, "") for key in allowed_keys if key.lower() != "date"
        ]
        logger.debug(f"Extracted row data: {len(row_data)} values")

        grouped[date].append({"data": row_data})
        processed_reports += 1

    logger.info(f"Report grouping completed: {processed_reports} reports grouped into {len(grouped)} date groups")
    logger.info(f"Unique dates found: {sorted(unique_dates)}")
    logger.debug(f"Reports per date: {[(date, len(samples)) for date, samples in grouped.items()]}")

    final_grouped = [{"date": date, "sample": samples} for date, samples in grouped.items()]
    logger.info(f"Final grouped structure created: {len(final_grouped)} date groups")

    return final_grouped


def build_final_payload(custom_logo, pioneer_logo, titletext, header_labels, reports):
    """Build the final payload structure."""
    logger.info("Building final payload structure")
    logger.debug(f"Payload parameters: titletext='{titletext}', reports_count={len(reports) if reports else 0}")
    logger.debug(f"Header labels: {header_labels}")
    logger.debug(f"Logos provided: custom_logo={custom_logo is not None}, pioneer_logo={pioneer_logo is not None}")

    logger.info("Generating report timestamp")
    report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
    logger.debug(f"Report timestamp generated: {report_time}")

    payload = {
        "custom_logo": custom_logo,
        "pioneer_logo": pioneer_logo,
        "report_title": titletext,
        "reportDateTime": report_time,
        "data": {
            "reportDateTime": report_time,
            "headers": header_labels,
            "reports": reports,
        },
    }

    logger.info(f"Final payload structure built: {len(header_labels)} headers, {len(reports)} report groups")
    logger.debug(f"Payload keys: {list(payload.keys())}")
    logger.debug(f"Data section keys: {list(payload['data'].keys())}")

    return payload


def convert_utc_to_pst(dt_str):
    logger.debug(f"Starting UTC to PST conversion: input='{dt_str}'")

    try:
        logger.debug("Attempting to parse datetime string in UTC")
        dt_utc = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=utc)
        logger.debug(f"Successfully parsed UTC datetime: {dt_utc}")

        pst_datetime = dt_utc.astimezone(pst)
        converted_str = pst_datetime.strftime("%Y-%m-%d %H:%M:%S")
        logger.debug(f"Successfully converted to PST: {converted_str}")
        logger.info(f"UTC to PST conversion completed: '{dt_str}' -> '{converted_str}'")

        return converted_str

    except Exception as e:
        logger.warning(f"Failed to convert UTC to PST: input='{dt_str}', error={e}")
        logger.debug(f"Returning original string unchanged: '{dt_str}'")
        return dt_str


def structure_location_payload(
        data,
        custom_logo=None,
        schedule=None,
        template_type=None,
        pioneer_logo=None,
        report_name="None",
        titletext="None",
):
    logger.info(f"Starting location payload structuring: report_name={report_name}")
    logger.debug(f"Parameters: template_type={template_type}, titletext='{titletext}'")
    logger.debug(f"Data input size: {len(data) if data else 0} customer records")
    logger.debug(f"Logos provided: custom_logo={custom_logo is not None}, pioneer_logo={pioneer_logo is not None}")

    logger.info("Extracting column configuration from schedule")
    column_headers = getattr(schedule, "column_headers", []) if schedule else []
    logger.debug(f"Found {len(column_headers)} column headers")

    allowed_keys = [
        col["headerValue"]
        for col in column_headers
        if "headerValue" in col and col["headerValue"].lower() != "date"
    ]

    header_labels = [
        col["headerText"]
        for col in column_headers
        if "headerText" in col and col["headerText"].lower() != "date"
    ]

    logger.info(f"Processed headers: {len(allowed_keys)} allowed keys, {len(header_labels)} labels")
    logger.debug(f"Allowed keys: {allowed_keys}")
    logger.debug(f"Header labels: {header_labels}")

    current_date = now().strftime("%m-%d-%Y")
    logger.debug(f"Current date: {current_date}")

    reports = []
    processed_customers = 0
    processed_sites = 0

    logger.info("Starting customer and site data processing for location reports")

    for customer_dict in data:
        if not isinstance(customer_dict, dict):
            logger.debug("Skipping non-dict customer data")
            continue

        logger.debug(f"Processing customer dict: {list(customer_dict.keys())}")
        processed_customers += 1

        for customer, sites in customer_dict.items():
            logger.info(f"Processing customer: {customer} with {len(sites) if isinstance(sites, list) else 0} sites")

            for site in sites:
                processed_sites += 1

                site_id = site.get("site_id", "--")
                site_name = site.get("site_details", {}).get("name", "--")
                location_data = site.get("location_data", {})

                logger.debug(f"Processing site: {site_name} (ID: {site_id})")
                logger.debug(f"Location data keys: {list(location_data.keys()) if location_data else []}")

                current_location = location_data.get("current_location", "--")
                previous_location = location_data.get("previous_location", "--")
                logger.debug(f"Locations: current='{current_location}', previous='{previous_location}'")

                logger.debug(f"Getting customer profile name for: {customer}")
                customer_profile = get_customer_name_from_type(customer)
                logger.debug(f"Customer profile resolved: {customer_profile}")

                logger.debug("Building location report structure")
                report = {
                    "customer": customer_profile,
                    "site_id": site_id,
                    "site_name": site_name,
                    "unit": site_name,
                    "current_location": current_location,
                    "previous_location": previous_location,
                    "movement": location_data.get("movement", "--"),
                    "start_date": convert_utc_to_pst(location_data.get("start_date", "--")),
                    "end_date": convert_utc_to_pst(location_data.get("end_date", "--")),
                    "history": location_data.get("history", "--"),
                }
                logger.debug(f"Location report created with {len(report)} fields")
                logger.debug(f"Date conversions: start_date={report['start_date']}, end_date={report['end_date']}")

                logger.debug("Applying allowed keys filtering")
                filtered = {
                    k: v
                    for k, v in report.items()
                    if not allowed_keys or k in allowed_keys
                }
                logger.debug(f"Filtering completed: {len(report)} -> {len(filtered)} fields")

                if report_name != "WeeklyEnergyUsage":
                    logger.debug(f"Adding current date to report (not WeeklyEnergyUsage): {current_date}")
                    filtered["date"] = current_date

                reports.append({"values": filtered})
                logger.debug(f"Added location report for site {site_name}")

    logger.info(
        f"Location data processing completed: {processed_customers} customers, {processed_sites} sites, {len(reports)} reports")

    # Sorting and grouping
    logger.info("Starting report sorting and grouping")

    if report_name == "DailyVehicleLocation":
        logger.info("Applying DailyVehicleLocation sorting (by customer, then site_name)")
        all_reports = sorted(
            reports,
            key=lambda x: (
                x["values"].get("customer", ""),
                x["values"].get("site_name", "")
            )
        )
    else:
        logger.info("Applying standard sorting (by site_name)")
        all_reports = sorted(reports, key=lambda x: x["values"].get("site_name", ""))

    logger.debug(f"Reports sorted: {len(all_reports)} reports")

    logger.info("Grouping sorted reports by date")
    grouped = defaultdict(list)
    processed_for_grouping = 0

    for report in all_reports:
        val_dict = report["values"]
        date = val_dict.get("date")
        row_data = [
            val_dict.get(key, "") for key in allowed_keys if key.lower() != "date"
        ]
        grouped[date].append({"data": row_data})
        processed_for_grouping += 1

    logger.info(f"Grouping completed: {processed_for_grouping} reports grouped into {len(grouped)} date groups")

    formatted_reports = [
        {"date": date, "sample": samples} for date, samples in grouped.items()
    ]
    logger.info(f"Formatted reports created: {len(formatted_reports)} date groups")

    logger.info("Generating report timestamp and building final payload")
    report_time = now().strftime("%B %d, %Y  %I:%M %p PST")
    logger.debug(f"Report timestamp: {report_time}")

    payload = {
        "custom_logo": custom_logo,
        "pioneer_logo": pioneer_logo,
        "report_title": titletext,
        "reportDateTime": report_time,
        "data": {
            "reportDateTime": report_time,
            "headers": header_labels,
            "reports": formatted_reports,
        },
    }

    logger.info(
        f"Location payload structuring completed: {len(formatted_reports)} report groups, {len(header_labels)} headers")
    logger.debug(f"Final payload keys: {list(payload.keys())}")

    return payload


def get_week_dates():
    logger.info("Calculating week date range for report")

    yesterday = datetime.today() - timedelta(days=1)
    logger.debug(f"Yesterday calculated: {yesterday.strftime('%Y-%m-%d')}")

    start_date = yesterday - timedelta(days=6)  # 7 days total, ending yesterday
    logger.debug(f"Start date calculated: {start_date.strftime('%Y-%m-%d')}")

    start_date_str = start_date.strftime("%Y-%m-%d")
    end_date_str = yesterday.strftime("%Y-%m-%d")

    logger.info(f"Week date range calculated: {start_date_str} to {end_date_str} (7 days)")

    return start_date_str, end_date_str


def get_payload_config(filter_customer_type, logo_url):
    logger.info(f"Getting payload configuration: filter_customer_type='{filter_customer_type}'")
    logger.debug(f"Logo URL provided: {logo_url}")

    config = {
        "EngineHours": {
            "logo": logo_url,
            "value_names": ["Engine Hours"],
            "customer": filter_customer_type,
            "data_fn": datatable_report,
        },
        "FuelLevel": {
            "logo": logo_url,
            "value_names": ["Fuel Level"],
            "customer": filter_customer_type,
            "data_fn": datatable_report,
        },
        "DailySystemStatus": {
            "logo": logo_url,
            "value_names": [
                "Running",
                "Supplying Load",
                "Fuel Level",
                "Solar Battery(SOC)",
                "Solar Battery(Voltage)",
                "Generator Battery(Voltage)",
                "Current Load (Watt)",
                "Battery State",
                "PV Gen(Watt)",
                "Coolant Temp",
                "Engine Hours",
                "Last Service",
                "Battery Voltage",
            ],
            "customer": filter_customer_type,
            "data_fn": datatable_report,
        },
        "WeeklyEnergyUsage": {
            "logo": logo_url,
            "value_names": ["Fuel Level", "Engine Hours"],
            "customer": filter_customer_type,
            "data_fn": WeeklyData,
        },
        "DailyVehicleLocation": {
            "logo": logo_url,
            "value_names": ["Current Location", "Movement"],
            "value_names": ["Current Location", "Movement"],
            "customer": filter_customer_type,
            "data_fn": site_location_report,
        },
        "DailyAlarmStatus": {
            "logo": logo_url,
            "value_names": [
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
                "High Battery Volts",
                "Low Battery Volts",
                "Low Coolant Level",
                "Oil Pressure Low",
                "Pre High Engine Temp",
                "Pre Low Oil Pressure",
            ],
            "customer": filter_customer_type,
            "data_fn": datatable_report,
        },
        "FuelConsumptionReport": {
            "logo": logo_url,
            "value_names": ["Fuel Level", "Engine Hours", "KWH Generated"],
            "customer": filter_customer_type,
            "data_fn": fuel_consumption_report,
        },
    }

    logger.info(f"Payload configuration created with {len(config)} report types")
    logger.debug(f"Available report types: {list(config.keys())}")

    return config


def log_report_generation(
        report_schedule_id,
        description=None,
        email_sent=False,
        formats=None,
        report_paths=None,
):
    logger.info(f"Logging report generation: report_schedule_id={report_schedule_id}")
    logger.debug(f"Log parameters: description='{description}', email_sent={email_sent}")
    logger.debug(f"Formats: {formats}, report_paths: {report_paths}")

    try:
        logger.info(f"Looking up ReportSchedule: id={report_schedule_id}")
        report_schedule = ReportSchedule.objects.get(id=report_schedule_id)
        logger.debug(f"Found ReportSchedule: report_type={report_schedule.report_type}")

        logger.info("Creating ReportLog entry")
        report_log = ReportLog.objects.create(
            report_schedule=report_schedule,
            description=description,
            email_sent=email_sent,
            formats=formats or [],
            report_paths=report_paths or {},
        )
        logger.info(f"ReportLog created successfully: id={report_log.id}")

    except ReportSchedule.DoesNotExist:
        logger.error(f"ReportSchedule not found: id={report_schedule_id}")
        # Handle the case where the report schedule does not exist
        pass


class WeeklyData:
    """Given a start date, end date, target time, it fetches values for each day
    for the target time. It also fetches the closest reading for that target time"""

    def __init__(self, start_date, end_date, target_time, value_name, customer):
        logger.info(f"Initializing WeeklyData: start_date={start_date}, end_date={end_date}, customer={customer}")
        logger.debug(f"Parameters: target_time={target_time}, value_name={value_name}")

        self.start_date = start_date
        self.end_date = end_date
        self.target_time = datetime.strptime(target_time, "%H:%M:%S").time()
        self.value_name = value_name
        self.customer = customer
        self.site_ids = []

        logger.debug(f"Parsed target_time: {self.target_time}")
        logger.info("WeeklyData initialization completed")

    def get_target_datetimes(self):
        logger.info("Calculating target datetimes for weekly data")

        start_date_obj = datetime.strptime(self.start_date, "%Y-%m-%d")
        end_date_obj = datetime.strptime(self.end_date, "%Y-%m-%d")
        days = (end_date_obj - start_date_obj).days + 1

        logger.debug(f"Date range: {start_date_obj} to {end_date_obj}, total days: {days}")

        target_datetimes = [
            datetime.combine(start_date_obj + timedelta(days=i), self.target_time)
            for i in range(days)
        ]

        logger.info(f"Generated {len(target_datetimes)} target datetimes")
        logger.debug(f"Target datetimes: {[dt.strftime('%Y-%m-%d %H:%M:%S') for dt in target_datetimes]}")

        return target_datetimes

    def get_target_dates(self):
        """Get list of dates for fuel level queries"""
        logger.info("Calculating target dates for fuel level queries")

        start_date_obj = datetime.strptime(self.start_date, "%Y-%m-%d")
        end_date_obj = datetime.strptime(self.end_date, "%Y-%m-%d")
        days = (end_date_obj - start_date_obj).days + 1

        logger.debug(f"Date range: {start_date_obj} to {end_date_obj}, total days: {days}")

        target_dates = [
            start_date_obj + timedelta(days=i)
            for i in range(days)
        ]

        logger.info(f"Generated {len(target_dates)} target dates for fuel level queries")
        logger.debug(f"Target dates: {[dt.strftime('%Y-%m-%d') for dt in target_dates]}")

        return target_dates

    def get_closest_reading(self, target_dt):
        """To be used to get the *closest reading* for the target datetime"""
        logger.debug(f"Getting closest reading for target datetime: {target_dt}")
        logger.debug(f"Value name: {self.value_name}")

        res = (
            DataTable.objects.filter(
                value_name=self.value_name, value_datetime__date=target_dt.date()
            )
            .annotate(time_diff=F("value_datetime") - target_dt)
            .order_by("time_diff")
            .first()
        )

        if res:
            logger.debug(f"Closest reading found: value={res.value}, datetime={res.value_datetime}")
        else:
            logger.debug(f"No closest reading found for {target_dt}")

        return res

    def get_fuel_level_for_day(self, target_date):
        """Get fuel level data for a specific day (bchydro customer)"""
        logger.debug(f"Getting fuel level data for day: {target_date.strftime('%Y-%m-%d')}")
        logger.debug(f"Site IDs: {self.site_ids}")

        try:
            # Get fuel level data for the entire day from BCH-Fuel source
            logger.debug("Querying BCH-Fuel source for fuel level data")
            fuel_readings = (
                DataTable.objects.filter(
                    value_name="Fuel Level",
                    value_datetime__date=target_date.date(),
                    source_id="BCH-Fuel",
                    site_id__in=self.site_ids,
                )
                .order_by("value_datetime")
                .values(
                    "value_datetime",
                    "value_name",
                    "value",
                    "value_type",
                    "equipment_name",
                    "equipment_id",
                    "site_id",
                    "source_id",
                )
            )

            fuel_readings_list = list(fuel_readings)
            logger.info(f"Found {len(fuel_readings_list)} BCH-Fuel readings for {target_date.strftime('%Y-%m-%d')}")

            # Transform the fuel data to use bluepillar source and Gen_01 equipment
            logger.debug("Transforming BCH-Fuel readings to bluepillar/Gen_01 format")
            transformed_readings = []
            transformation_count = 0

            for reading in fuel_readings_list:
                # Check if this site has Gen_01 equipment
                site_id = reading['site_id']
                logger.debug(f"Checking if site {site_id} has Gen_01 equipment")

                if self.site_has_gen01(site_id):
                    transformed_reading = reading.copy()
                    transformed_reading['source_id'] = 'bluepillar'
                    transformed_reading['equipment_name'] = 'Gen_01'
                    transformed_reading['equipment_id'] = self.get_gen01_equipment_id(site_id)
                    transformed_readings.append(transformed_reading)
                    transformation_count += 1
                    logger.debug(f"Transformed reading for site {site_id}: {transformed_reading['value']}")
                else:
                    logger.debug(f"Site {site_id} does not have Gen_01 equipment, skipping transformation")

            logger.info(f"Transformed {transformation_count} BCH-Fuel readings to Gen_01 format")
            return transformed_readings

        except Exception as e:
            logger.error(f"Error getting fuel level data for {target_date}: {e}")
            return None

    def site_has_gen01(self, site_id):
        """Check if a site has Gen_01 equipment"""
        logger.debug(f"Checking if site {site_id} has Gen_01 equipment")

        try:
            has_gen01 = DataTable.objects.filter(
                site_id=site_id,
                equipment_name="Gen_01"
            ).exists()

            logger.debug(f"Site {site_id} Gen_01 check result: {has_gen01}")
            return has_gen01

        except Exception as e:
            logger.error(f"Error checking Gen_01 for site {site_id}: {e}")
            return False

    def get_gen01_equipment_id(self, site_id):
        """Get the equipment_id for Gen_01 at a specific site"""
        logger.debug(f"Getting Gen_01 equipment_id for site {site_id}")

        try:
            gen01_record = DataTable.objects.filter(
                site_id=site_id,
                equipment_name="Gen_01"
            ).first()

            equipment_id = gen01_record.equipment_id if gen01_record else None
            logger.debug(f"Gen_01 equipment_id for site {site_id}: {equipment_id}")

            return equipment_id

        except Exception as e:
            logger.error(f"Error getting Gen_01 equipment_id for site {site_id}: {e}")
            return None

    def fetch_readings(self):
        logger.info(f"Fetching readings for customer: {self.customer}")
        logger.debug(f"Value names: {self.value_name}")

        customer_results = {}
        tenants = [self.customer]

        if self.customer == "ALL":
            logger.info("Customer is ALL, fetching all tenants")
            tenants = Tenant.objects.all()
            logger.info(f"Found {len(tenants)} tenants to process")

        for tenant_index, tenant in enumerate(tenants):
            logger.info(f"Processing tenant {tenant_index + 1}/{len(tenants)}")

            results = []
            if isinstance(tenant, Tenant):
                schema = tenant.schema_name
                logger.debug(f"Using tenant object schema: {schema}")
            else:
                schema = tenant
                logger.debug(f"Using schema string: {schema}")

            logger.info(f"Switching to schema context: {schema}")
            with schema_context(schema):
                try:
                    logger.debug("Fetching site IDs for current schema")
                    self.site_ids = list(
                        Sites.objects.values_list("id", flat=True)
                    )  # ✅ Like in datatable_report
                    logger.info(f"Found {len(self.site_ids)} sites in schema {schema}")
                except Exception as e:
                    logger.error(f"Error fetching sites for schema {schema}: {e}")
                    continue

                # Handle Fuel Level separately for bchydro customer
                if schema == "bchydro" and "Fuel Level" in self.value_name:
                    logger.info("Processing BC Hydro customer with Fuel Level data - applying special handling")

                    # Split value_name into fuel and non-fuel values
                    fuel_values = [v for v in self.value_name if v == "Fuel Level"]
                    non_fuel_values = [v for v in self.value_name if v != "Fuel Level"]

                    logger.debug(f"Split values: fuel_values={fuel_values}, non_fuel_values={non_fuel_values}")

                    # Handle fuel level data (once per day)
                    logger.info("Processing fuel level data (daily readings)")
                    fuel_readings_count = 0
                    for target_date in self.get_target_dates():
                        fuel_readings = self.get_fuel_level_for_day(target_date)
                        if fuel_readings:
                            results.extend(fuel_readings)
                            fuel_readings_count += len(fuel_readings)

                    logger.info(f"Added {fuel_readings_count} fuel level readings for BC Hydro")

                    # Handle non-fuel data with specific target times
                    if non_fuel_values:
                        logger.info(f"Processing non-fuel values: {non_fuel_values}")
                        temp_value_name = self.value_name
                        self.value_name = non_fuel_values

                        non_fuel_readings_count = 0
                        for target_dt in self.get_target_datetimes():
                            reading = self.get_readings(target_dt)
                            if reading:
                                results.extend(reading)
                                non_fuel_readings_count += len(reading)

                        self.value_name = temp_value_name
                        logger.info(f"Added {non_fuel_readings_count} non-fuel readings for BC Hydro")
                else:
                    logger.info("Processing regular customer data (non-BC Hydro or non-fuel)")
                    # Regular processing for non-bchydro customers or non-fuel data
                    regular_readings_count = 0
                    for target_dt in self.get_target_datetimes():
                        reading = self.get_readings(target_dt)
                        if reading:
                            results.extend(reading)
                            regular_readings_count += len(reading)

                    logger.info(f"Added {regular_readings_count} regular readings for schema {schema}")

            customer_results[schema] = results
            logger.info(f"Schema {schema} processing completed: {len(results)} total readings")

        logger.info(f"Weekly data fetching completed: {len(customer_results)} schemas processed")
        print("customer_results", customer_results)
        return customer_results

    def get_readings(self, target_dt):
        """To be used to get the readings for the target datetime"""
        logger.debug(f"Getting readings for target datetime: {target_dt}")
        logger.debug(f"Value names: {self.value_name}, site IDs count: {len(self.site_ids)}")

        try:
            readings = (
                DataTable.objects.filter(
                    value_name__in=self.value_name,
                    value_datetime=target_dt,
                    site_id__in=self.site_ids,
                )
                .order_by("value_name")
                .values(
                    "value_datetime",
                    "value_name",
                    "value",
                    "value_type",
                    "equipment_name",
                    "equipment_id",
                    "site_id",
                    "source_id",
                )
            )

            readings_list = list(readings)
            logger.debug(f"Found {len(readings_list)} readings for target datetime {target_dt}")

            return readings_list

        except Exception as e:
            logger.error(f"Error getting readings for {target_dt}: {e}")
            return None

    def convert_str_to_dateobject(self, date_str):
        logger.debug(f"Converting string to date object: {date_str}")

        date_object = datetime.strptime(date_str, "%Y-%m-%d").date()
        logger.debug(f"Converted date: {date_object}")

        return date_object

    def to_serialized_json(self):
        logger.info("Starting WeeklyData serialization to JSON")

        logger.info("Fetching readings from all schemas")
        readings_by_schema = self.fetch_readings()
        combined_response = []

        logger.info(f"Processing {len(readings_by_schema)} schemas for serialization")

        for schema_index, (schema, records) in enumerate(readings_by_schema.items()):
            logger.info(f"Serializing schema {schema_index + 1}/{len(readings_by_schema)}: {schema}")
            logger.debug(f"Schema {schema} has {len(records)} records")

            with schema_context(schema):
                # Get all involved site_ids from the records
                site_ids = list({r.get("site") or r.get("site_id") for r in records})
                logger.debug(f"Found {len(site_ids)} unique sites in records: {site_ids}")

                logger.debug("Fetching site details for serialization")
                sites_queryset = Sites.objects.filter(id__in=site_ids)
                site_serializer = BasicSiteSerializer(sites_queryset, many=True)
                site_details_map = {site["id"]: site for site in site_serializer.data}
                logger.debug(f"Created site details map for {len(site_details_map)} sites")

                # Initialize per-site response
                logger.debug("Initializing per-site response structure")
                response_data = [
                    {
                        "site_id": site_id,
                        "site_details": site_details_map.get(site_id, {}),
                        "equipment_data": [],
                    }
                    for site_id in site_ids
                ]

                # Mapping for fast access
                site_response_map = {entry["site_id"]: entry for entry in response_data}

                # Group data per site and per equipment
                logger.info(f"Grouping {len(records)} records by site and equipment")
                equipment_count = 0
                data_entries_added = 0

                for record_index, r in enumerate(records):
                    logger.debug(f"Processing record {record_index + 1}/{len(records)}")

                    site_id = r.get("site") or r.get("site_id")
                    equipment_id = r.get("equipment_id")
                    equipment_name = r.get("equipment_name")

                    if not (site_id and equipment_id):
                        logger.debug(
                            f"Skipping record with missing site_id or equipment_id: site_id={site_id}, equipment_id={equipment_id}")
                        continue

                    equipment_data = site_response_map[site_id]["equipment_data"]

                    # Check if equipment already added
                    equipment_entry = next(
                        (
                            e
                            for e in equipment_data
                            if e["equipment_id"] == equipment_id
                        ),
                        None,
                    )

                    if not equipment_entry:
                        logger.debug(
                            f"Creating new equipment entry: equipment_id={equipment_id}, equipment_name={equipment_name}")
                        equipment_entry = {
                            "equipment_id": equipment_id,
                            "LiveStatus": "last-known-data",  # Weekly data = historical
                            "data": [],
                        }
                        equipment_data.append(equipment_entry)
                        equipment_count += 1

                    equipment_entry["data"].append(
                        {
                            "value_name": r["value_name"],
                            "value": r["value"],
                            "value_datetime": r["value_datetime"],
                            "source_id": r.get(
                                "source_id", "unknown"
                            ),  # Add if not present
                            "equipment_name": equipment_name,
                            "equipment_id": equipment_id,
                            "site": site_id,
                        }
                    )
                    data_entries_added += 1

                logger.info(
                    f"Schema {schema} grouping completed: {equipment_count} equipment entries, {data_entries_added} data entries")

                # Wrap under schema
                combined_response.append({schema: response_data})

        logger.info(f"WeeklyData serialization completed: {len(combined_response)} schema responses")
        logger.info("Converting Django objects to dictionary format")

        result = convert_django_objs_to_dict(combined_response)
        logger.info("WeeklyData to_serialized_json completed successfully")

        return result
