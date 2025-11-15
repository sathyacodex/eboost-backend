# ==========
# File: crudops/views / crudops api file
# Desc: Contains all API views for admins and customers related to the site
# =========
from datetime import timezone
import datetime
import requests
import dateutil.parser

from loguru import logger
import dateutil.parser as dt
from rest_framework.response import Response
from rest_framework import status
from django.http import JsonResponse
from rest_framework.decorators import (
    api_view,
    permission_classes,
)

from client.serializers import (
    SitesInfoSerializer,
)

from rest_framework.permissions import IsAuthenticated
from django_tenants.utils import schema_context, get_tenant_model

## MODEL IMPORTS
from client.serializers import (
    DataTableSerializer,
    OverallDataTableValueSerializer,
    WholeDataTableSerializer,
)
from client.serializers import SiteEquipmentSerializer
from client.models import DataTable
from client.models import Chargers

from charger.models import Session
from client.models import Sites
from charger.models import Connector
from charger.serializers import SessionSerializer
from charger.serializers import ConnectorSerializer
from django.core.management import call_command

# django exceptions
from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound
from utils.functions import unique_sorted_valuenames
from rest_framework import status
from django.utils.timezone import now
import datetime
from django.db.models import Max, Min, Q
from django.shortcuts import get_object_or_404
from utils.functions import flexible_permissions
from client.models import LatestEquipmentValue

import CONSTANTS

LIVE_FLAG_THRESHOLD = 45 * 60  # 45 minutes in seconds


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def graphdata(request, siteid, equipment_id):
    """
    API for returning time-series data on a range.
    """
    res = request.data
    with schema_context(request.requested_schema):
        if res.get("fromrange") and res.get("torange"):
            start_datetime = dt.parse(res["fromrange"])
            end_datetime = dt.parse(res["torange"])
            value_name = res.get("value_name")
            source_id = res.get("source_id")
        else:
            end_datetime = datetime.datetime.now(timezone.utc)
            # Default returns last 24hour data
            start_datetime = end_datetime - datetime.timedelta(hours=24)
            value_name = res.get("value_name")
            source_id = res.get("source_id")
        # refer: https://docs.djangoproject.com/en/4.2/ref/models/querysets/#range

        tasks = DataTable.objects.filter(
            source_id=source_id,
            value_name=value_name,
            site_id=siteid,
            equipment_id=equipment_id,
            value_datetime__range=(start_datetime, end_datetime),
        ).order_by("value_datetime")
        # __range: query results based on a range of values for a particular field, such as dates, numbers, or other comparable types
        serializer = DataTableSerializer(tasks, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def datatable_equipment_info(request, siteid):
    """API for getting data under General tab from the django dashboard. Request needs subdomain"""
    with schema_context(request.requested_schema):
        tasks = (
            DataTable.objects.filter(site_id=siteid)
            .filter(equipment_name__isnull=False)
            .distinct("equipment_id")
        )
        serializer = SiteEquipmentSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def datatable_values(request, siteid, equipment_id):
    """
    All unique table values, so it can be used to know what values are stored in DataTable
    """

    res = request.data
    if res.get("source_id"):
        # -id: Values in decending order which gives last 50 values. values_list retruns list of objects with flat arg
        with schema_context(request.requested_schema):
            last50values = (
                DataTable.objects.filter(
                    site_id=siteid,
                    source_id=res["source_id"],
                    equipment_id=equipment_id,
                )
                .order_by("-id")
                .values_list("value_name", flat=True)[:50]
            )
            # To achieve distinct values after slicing, we need built-in set() to remove duplicates from the sliced QuerySet.
            return Response(sorted(set(last50values)), status=status.HTTP_200_OK)
    return Response(
        {"Error": "source_id not given!"}, status=status.HTTP_400_BAD_REQUEST
    )


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def datatable_values_v2(request, siteid):
    """Returns latest N records from DataTable"""
    with schema_context(request.requested_schema):
        last50values = DataTable.objects.filter(site_id=siteid).order_by("-id")[:50]
        serializer = OverallDataTableValueSerializer(last50values, many=True)
        usv = unique_sorted_valuenames(serializer.data)
        return Response(usv, status=status.HTTP_200_OK)


# FIXME: minutes=25 maynot always be the case. Needs re-considerations


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def live_bp_values(request, siteid):
    """
    FIXME: Find which view is more appropriate
    """
    res = request.data
    if res.get("source_id"):
        with schema_context(request.requested_schema):
            # refer Distinct: https://docs.djangoproject.com/en/4.2/ref/models/querysets/#distinct
            end_datetime = datetime.datetime.now(timezone.utc)
            # give last 15 minutes values
            start_datetime = end_datetime - datetime.timedelta(minutes=17)
            # print(f"DateRequested: {start_datetime.hour}:{start_datetime.minute} upto {end_datetime.hour}: {end_datetime.minute}")
            tasks = (
                DataTable.objects.filter(
                    site_id=siteid,
                    source_id=res["source_id"],
                    value_datetime__range=(start_datetime, end_datetime),
                ).order_by("value_name")
                # .distinct("value_name")
            )
            # Distinct: Returns a new QuerySet that uses SELECT DISTINCT in its SQL query
            serializer = DataTableSerializer(tasks, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(
            {"Error": "source_id not given!"}, status=status.HTTP_400_BAD_REQUEST
        )


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def live_bp_values_v2(request, siteid, equipment_id):
    """
    Get 'last_known_datetime' value
    IF 'current_time' minus 'last_known_datetime' > 30 minutes
        THEN return None
    ELSE
        Return all values within 'last_known_datetime'
    """
    live_flag = None  # initial state of live_flag set to None
    current_utc_time = datetime.datetime.now(timezone.utc)
    with schema_context(request.requested_schema):
        try:
            last_known_datetime = (
                DataTable.objects.filter(site_id=siteid, equipment_id=equipment_id)
                .latest("value_datetime")
                .value_datetime
            )
        except DataTable.DoesNotExist:
            logging.info(
                "No data found for: '%s', site: %s \n", request.requested_schema, siteid
            )
            return Response([], status=status.HTTP_200_OK)

        time_difference = current_utc_time - last_known_datetime
        if time_difference.total_seconds() > 30 * 60:
            logger.warning(
                "No data found for '%s' , site:'%s' for last 30 minutes",
                request.requested_schema,
                siteid,
            )
            live_flag = "last-known-data"
        elif (
            time_difference.total_seconds() < 30 * 60
        ):  # Data seems fresh and lt 30 mins old
            live_flag = "live"
            # Given a datetime object, isoformat() output in <str> as "2024-07-18T05:30:00+00:00"
        last_known_datetime_str = last_known_datetime.isoformat()
        # Get all values within 30 minutes
        tasks = DataTable.objects.filter(
            site_id=siteid,
            value_datetime=last_known_datetime_str,
            equipment_id=equipment_id,
        )
        serializer = DataTableSerializer(tasks, many=True)

        final_data = list(serializer.data)
        final_data.append([{"LiveStatus": live_flag}])
        return Response(final_data, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated])
def latest_source_data(request):
    """
    Fetch latest data for each source_id in the table.
    """
    siteid = request.query_params.get("siteid")  # Access siteid from query parameters
    source_id = request.query_params.get("source_id")
    if not siteid:
        return Response(
            {"error": "siteid is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    if not source_id:
        return Response(
            {"error": "source_id is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(request.requested_schema):
        data = DataTable.objects.filter(site_id=siteid, source_id=source_id).distinct(
            "source_id"
        )
        serializer = DataTableSerializer(data, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# method to combine and create site structure
def fetch_and_group_data(sites):
    equipment = (
        DataTable.objects.filter(site_id__in=sites)
        .values_list("site_id", "equipment_id")
        .distinct()
    )

    equipment_by_site = {}
    for site_id, eq_id in equipment:
        if site_id not in equipment_by_site:
            equipment_by_site[site_id] = {}
        if eq_id not in equipment_by_site[site_id]:
            equipment_by_site[site_id][eq_id] = []

        equipment_by_site[site_id][eq_id].append(eq_id)

    return equipment_by_site


from django.db.models import Q

#
# @api_view(["GET"])
# @handle_customer_notfound
# @flexible_permissions([IsAuthenticated, SchemaAccessPermission])
# def live_bp_values_v3(request):
#     """Returns live_bp_values of all sites/equipments under a customer"""
#     current_utc_time = now()  # Use Django's timezone-aware `now()`
#     response_data = []
#     requested_schema = request.requested_schema  # Get the requested schema/customer
#
#     # Get siteId from query parameters
#     site_id_filter = request.query_params.get("siteId", None)
#
#     with schema_context(requested_schema):
#         try:
#             # Get all sites associated with the customer
#             sites_queryset = Sites.objects.all()
#             sites = list(sites_queryset.values_list("id", flat=True))
#         except Exception as e:
#             return Response(
#                 {"detail": f"Error fetching sites: {str(e)}"},
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )
#
#         if not sites:
#             return Response(response_data, status=status.HTTP_200_OK)
#
#         # Filter sites based on siteId if provided
#         if site_id_filter:
#             try:
#                 site_id_filter = int(site_id_filter)
#             except ValueError:
#                 return Response(
#                     {"detail": "Invalid siteId format."},
#                     status=status.HTTP_400_BAD_REQUEST,
#                 )
#
#             if site_id_filter not in sites:
#                 return Response(
#                     {"detail": "Invalid siteId."}, status=status.HTTP_400_BAD_REQUEST
#                 )
#
#             sites_queryset = sites_queryset.filter(id=site_id_filter)
#             sites = [site_id_filter]
#
#         # Serialize site details first
#         serializer = SitesInfoSerializer(sites_queryset, many=True)
#         site_details_map = {site["id"]: site for site in serializer.data}
#
#         # Initialize response with site details for all sites
#         response_data = [
#             {
#                 "site_id": site_id,
#                 "site_details": site_details_map.get(site_id, {}),
#                 "requested_schema": requested_schema,
#                 "equipment_data": [],
#             }
#             for site_id in sites
#         ]
#
#         # Fetch latest timestamps for all equipment across filtered sites
#         try:
#             latest_data = (
#                 DataTable.objects.filter(site_id__in=sites, equipment_id__isnull=False)
#                 .values("site_id", "equipment_id")
#                 .annotate(latest_value_datetime=Max("value_datetime"))
#             )
#         except Exception as e:
#             return Response(
#                 {"detail": f"Error fetching latest data: {str(e)}"},
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )
#
#         # If there's no data in DataTable, return the response with just site details
#         if not latest_data:
#             return Response(response_data, status=status.HTTP_200_OK)
#
#         # Build a Q object to filter all data matching the latest timestamps
#         filters = Q()
#         for item in latest_data:
#             filters |= Q(
#                 site_id=item["site_id"],
#                 equipment_id=item["equipment_id"],
#                 value_datetime=item["latest_value_datetime"],
#             )
#
#         # Fetch all data matching the filters in one query
#         try:
#             all_data = DataTable.objects.filter(filters)
#         except Exception as e:
#             return Response(
#                 {"detail": f"Error fetching data: {str(e)}"},
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )
#
#         # Create a map of site_id to response object for easier updating
#         response_map = {item["site_id"]: item for item in response_data}
#
#         # Organize data into the response structure
#         for entry in all_data:
#             site_id = entry.site_id
#             equipment_id = entry.equipment_id
#             value_datetime = entry.value_datetime
#
#             if not value_datetime:
#                 continue
#
#             time_difference = current_utc_time - value_datetime
#             live_flag = (
#                 "live"
#                 if time_difference.total_seconds() < 45 * 60
#                 else "last-known-data"
#             )
#
#             # Find the existing equipment data or create new
#             equipment_data = response_map[site_id]["equipment_data"]
#             equipment_entry = next(
#                 (
#                     item
#                     for item in equipment_data
#                     if item["equipment_id"] == equipment_id
#                 ),
#                 None,
#             )
#
#             if not equipment_entry:
#                 equipment_entry = {
#                     "equipment_id": equipment_id,
#                     "LiveStatus": live_flag,
#                     "data": [],
#                 }
#                 equipment_data.append(equipment_entry)
#
#             equipment_entry["data"].append(
#                 {
#                     "value_name": entry.value_name,
#                     "value": entry.value,
#                     "value_datetime": entry.value_datetime,
#                     "value_type": entry.value_type,
#                     "source_id": entry.source_id,
#                     "equipment_name": entry.equipment_name,
#                     "equipment_id": entry.equipment_id,
#                     "site": entry.site_id,
#                     "id": entry.id,
#                 }
#             )
#
#     return Response(response_data, status=status.HTTP_200_OK)


# Api with latest values alone
@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def live_bp_values_v3(request, customer=None):
    """Returns live_bp_values from pre-computed latest_equipment_values table"""
    response_data = []
    if customer:
        requested_schema = customer
    else:
        requested_schema = request.requested_schema
    site_id_filter = request.query_params.get("siteId", None)

    with schema_context(requested_schema):
        try:
            # Get all sites first (unchanged from your original)
            sites_queryset = Sites.objects.all()
            if site_id_filter:
                try:
                    site_id_filter = int(site_id_filter)
                    sites_queryset = sites_queryset.filter(id=site_id_filter)
                except ValueError:
                    return Response(
                        {"detail": "Invalid siteId format."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            sites = list(sites_queryset.values_list("id", flat=True))
            if not sites:
                return Response(response_data, status=status.HTTP_200_OK)

            # Serialize site details (unchanged)
            serializer = SitesInfoSerializer(sites_queryset, many=True)
            site_details_map = {site["id"]: site for site in serializer.data}

            # Query latest_equipment_values for all sites
            # This assumes LatestEquipmentValue has the same fields as DataTable
            latest_equipment_data = (
                LatestEquipmentValue.objects.filter(site_id__in=sites)
                .select_related("site")
                .order_by("equipment_id", "value_name")
            )

            # Organize data by site and equipment
            current_utc_time = now()
            equipment_map = {}

            for entry in latest_equipment_data:
                site_id = entry.site_id
                equipment_id = entry.equipment_id

                # Build equipment entry if not exists
                if equipment_id not in equipment_map.get(site_id, {}):
                    equipment_map.setdefault(site_id, {})[equipment_id] = {
                        "equipment_id": equipment_id,
                        "latest_timestamp": entry.value_datetime,  # Initialize with first timestamp
                        "data": [],
                    }

                # Update latest timestamp for this equipment
                if (
                    entry.value_datetime
                    > equipment_map[site_id][equipment_id]["latest_timestamp"]
                ):
                    equipment_map[site_id][equipment_id][
                        "latest_timestamp"
                    ] = entry.value_datetime

                # Append data point
                equipment_map[site_id][equipment_id]["data"].append(
                    {
                        "value_name": entry.value_name,
                        "value": entry.value,
                        "value_datetime": entry.value_datetime,
                        "value_type": entry.value_type,
                        "source_id": entry.source_id,
                        "equipment_name": entry.equipment_name,
                        "equipment_id": entry.equipment_id,
                        "site": entry.site_id,
                        "id": entry.id,
                    }
                )
            logger.debug(f"equipment_map after processing: {equipment_map}")

            # Calculate live status and build final response
            for site_id, equipment_dict in equipment_map.items():
                for equipment_id, equipment_data in equipment_dict.items():
                    # Calculate live status based on latest timestamp
                    time_diff = (
                        current_utc_time - equipment_data["latest_timestamp"]
                    ).total_seconds()
                    live_flag = (
                        "live" if time_diff < LIVE_FLAG_THRESHOLD else "last-known-data"
                    )

                    # Add live status to equipment data
                    equipment_data["LiveStatus"] = live_flag

            # Build final response
            response_data = [
                {
                    "site_id": site_id,
                    "site_details": site_details_map.get(site_id, {}),
                    "requested_schema": requested_schema,
                    "equipment_data": [
                        {
                            "equipment_id": equipment_data["equipment_id"],
                            "LiveStatus": equipment_data["LiveStatus"],
                            "latest_timestamp": equipment_data["latest_timestamp"],
                            "data": equipment_data["data"],
                        }
                        for equipment_data in equipment.values()
                    ],
                }
                for site_id, equipment in equipment_map.items()
            ]

        except Exception as e:
            return Response(
                {"detail": f"Error fetching data: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    return Response(response_data, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def fetch_weather_data(request):
    lat = request.query_params.get("lat")
    lon = request.query_params.get("lon")

    if not lat or not lon:
        return Response(
            {"error": "Latitude and longitude are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Forward request to OpenWeatherMap API
    try:
        open_weather_url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={CONSTANTS.WEATHER_API_KEY}"
        response = requests.get(open_weather_url)
        response.raise_for_status()  # Raise exception for HTTP errors

        return JsonResponse(
            response.json(), safe=False
        )  # Return the OpenWeatherMap response

    except requests.exceptions.RequestException as e:
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def connector_session_summary(request, siteid):
    """Gets all summary under a Given Site-charger"""
    from_date = request.GET.get("from_date")
    to_date = request.GET.get("to_date")

    # Request must have a from_date and to_date, else return 400, else parse it
    if from_date is None or to_date is None:
        return Response(
            "'from_date' and 'to_date' are required",
            status=status.HTTP_400_BAD_REQUEST,
        )
    else:
        from_date = dateutil.parser.isoparse(request.GET.get("from_date"))
        to_date = dateutil.parser.isoparse(request.GET.get("to_date"))

    with schema_context(request.requested_schema):
        all_chargers = Chargers.objects.filter(site=siteid)
        # https://docs.djangoproject.com/en/5.0/ref/models/querysets/#in
        all_sessions = Session.objects.filter(
            charger__in=all_chargers,
            event_time__gte=from_date,
            event_time__lte=to_date,
        )
        all_connector_status = Connector.objects.filter(
            charger__in=all_chargers,
            event_time__gte=from_date,
            event_time__lte=to_date,
        )
        session_serializer = SessionSerializer(all_sessions, many=True)
        connector_serializer = ConnectorSerializer(all_connector_status, many=True)
        # TODO: CHECK IF "depth=1" in SessionSerializer affects write ops in API
        # TODO: CHECK If eDRV webhook can write session since 'depth=1' is enabled
        data = [
            {"session": session_serializer.data, "connector": connector_serializer.data}
        ]
        return Response(data, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def factory_api_v1(request):
    current_utc_time = now()
    site_id_filter = request.query_params.get("siteId", None)
    response_data = []

    TenantModel = get_tenant_model()
    all_tenants = TenantModel.objects.exclude(schema_name="public")

    for tenant in all_tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            try:
                sites_queryset = Sites.objects.all()
                if site_id_filter:
                    try:
                        site_id_filter = int(site_id_filter)
                        sites_queryset = sites_queryset.filter(id=site_id_filter)
                    except ValueError:
                        continue  # Skip invalid siteId

                sites = list(sites_queryset.values_list("id", flat=True))
                if not sites:
                    continue  # Skip if no sites in this schema

                # Fetch equipment data for this tenant
                equipment_data = (
                    LatestEquipmentValue.objects.filter(site_id__in=sites)
                    .select_related("site")
                    .values(
                        "site_id",
                        "equipment_id",
                        "equipment_name",
                        "value_name",
                        "value",
                        "value_datetime",
                        "value_type",
                        "source_id",
                        "id",
                    )
                )

                # Build site details map
                site_details_map = {
                    site.id: SitesInfoSerializer(site).data for site in sites_queryset
                }

                # Group equipment data by site
                equipment_by_site = {}
                for item in equipment_data:
                    site_id = item["site_id"]
                    if site_id not in equipment_by_site:
                        equipment_by_site[site_id] = []
                    equipment_by_site[site_id].append(item)

                # Prepare per-site data for this schema
                schema_sites = []
                for site_id in sites:
                    site_equipment = equipment_by_site.get(site_id, [])
                    equipment_list = []

                    # Group by equipment_id
                    equipment_groups = {}
                    for eq in site_equipment:
                        eq_id = eq["equipment_id"]
                        if eq_id not in equipment_groups:
                            time_diff = (
                                current_utc_time - eq["value_datetime"]
                            ).total_seconds()
                            live_status = (
                                "live" if time_diff < 2700 else "last-known-data"
                            )
                            equipment_groups[eq_id] = {
                                "equipment_id": eq_id,
                                "LiveStatus": live_status,
                                "data": [],
                            }
                        equipment_groups[eq_id]["data"].append(
                            {
                                k: v
                                for k, v in eq.items()
                                if k not in ["site_id", "equipment_id"]
                            }
                        )

                    schema_sites.append(
                        {
                            "site_id": site_id,
                            "site_details": site_details_map.get(site_id, {}),
                            "equipment_data": list(equipment_groups.values()),
                        }
                    )

                # Only add if this schema has data
                if schema_sites:
                    response_data.append({schema_name: {"sites": schema_sites}})

            except Exception as e:
                logger.error(f"Error in schema {schema_name}: {str(e)}")
                continue

    return Response(response_data, status=status.HTTP_200_OK)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def factory_api_v2(request):
    current_utc_time = now()
    site_id_filter = request.query_params.get("siteId", None)
    response_data = []

    TenantModel = get_tenant_model()
    all_tenants = TenantModel.objects.exclude(schema_name="public")

    for tenant in all_tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            try:
                sites_queryset = Sites.objects.all()
                if site_id_filter:
                    try:
                        site_id_filter = int(site_id_filter)
                        sites_queryset = sites_queryset.filter(id=site_id_filter)
                    except ValueError:
                        continue  # Skip invalid siteId

                sites = list(sites_queryset.values_list("id", flat=True))
                if not sites:
                    continue  # Skip if no sites in this schema

                # Fetch equipment data for this tenant
                equipment_data = (
                    LatestEquipmentValue.objects.filter(site_id__in=sites)
                    .select_related("site")
                    .values(
                        "site_id",
                        "equipment_id",
                        "equipment_name",
                        "value_name",
                        "value",
                        "value_datetime",
                        "value_type",
                        "source_id",
                        "id",
                    )
                )

                # Build site details map
                site_details_map = {
                    site.id: SitesInfoSerializer(site).data for site in sites_queryset
                }

                # Group equipment data by site and equipment, tracking latest timestamps
                equipment_by_site = {}
                for item in equipment_data:
                    site_id = item["site_id"]
                    equipment_id = item["equipment_id"]

                    if site_id not in equipment_by_site:
                        equipment_by_site[site_id] = {}

                    if equipment_id not in equipment_by_site[site_id]:
                        equipment_by_site[site_id][equipment_id] = {
                            "equipment_id": equipment_id,
                            "latest_timestamp": item["value_datetime"],
                            "data": [],
                        }

                    # Update latest timestamp for this equipment
                    if (
                        item["value_datetime"]
                        > equipment_by_site[site_id][equipment_id]["latest_timestamp"]
                    ):
                        equipment_by_site[site_id][equipment_id]["latest_timestamp"] = (
                            item["value_datetime"]
                        )

                    # Add data point
                    equipment_by_site[site_id][equipment_id]["data"].append(
                        {
                            k: v
                            for k, v in item.items()
                            if k not in ["site_id", "equipment_id"]
                        }
                    )

                # Prepare per-site data for this schema
                schema_sites = []
                for site_id in sites:
                    site_equipment = equipment_by_site.get(site_id, {})
                    equipment_list = []

                    # Calculate live status based on latest timestamp per equipment
                    for equipment_id, equipment_data in site_equipment.items():
                        time_diff = (
                            current_utc_time - equipment_data["latest_timestamp"]
                        ).total_seconds()
                        live_status = (
                            "live"
                            if time_diff < LIVE_FLAG_THRESHOLD
                            else "last-known-data"  # 45 minutes = 2700 seconds
                        )

                        equipment_list.append(
                            {
                                "equipment_id": equipment_id,
                                "LiveStatus": live_status,
                                "latest_timestamp": equipment_data["latest_timestamp"],
                                "data": equipment_data["data"],
                            }
                        )

                    schema_sites.append(
                        {
                            "site_id": site_id,
                            "site_details": site_details_map.get(site_id, {}),
                            "equipment_data": equipment_list,
                        }
                    )

                # Only add if this schema has data
                if schema_sites:
                    response_data.append({schema_name: {"sites": schema_sites}})

            except Exception as e:
                logger.error(f"Error in schema {schema_name}: {str(e)}")
                continue

    return Response(response_data, status=status.HTTP_200_OK)


@api_view(["POST"])
def deploy_trigger_latest_values(request):
    if request.method == "POST":
        try:
            call_command("deploy_latest_values_triggers")
            return Response({"msg": "Successfully Deployed"}, 200)
        except Exception as e:
            return Response({"error": str(e)}, status=500)
    return None


@api_view(["POST"])
def disable_trigger_api(request):
    if request.method == "POST":
        try:
            call_command("disable_latest_values_triggers")
            return Response({"detail": "Trigger disabled successfully."}, 200)
        except Exception as e:
            return Response({"error": str(e)}, status=500)
    return None


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def monthly_kwh_generator(request, siteid, equipment_id):
    """
    API for returning monthly kWh generation data for powerKWHGENERATOR.
    Returns data from 1st of current month to current date/time for kWh value_name.
    Calculates the difference to show total kWh generated.
    """
    # Validate required parameters
    source_id = request.data.get("source_id")
    if not source_id:
        return Response(
            {"error": "source_id is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(request.requested_schema):
        try:
            # Get current datetime using Django's timezone-aware now()
            end_datetime = now()

            # Calculate start of current month (1st day at 00:00:00)
            start_datetime = end_datetime.replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )

            # Use optimized SQL query to get first and last readings
            from django.db import connection

            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        MIN(value_datetime) as first_datetime,
                        MAX(value_datetime) as last_datetime,
                        (SELECT value FROM client_datatable
                         WHERE source_id = %s AND value_name = 'kWh'
                         AND site_id = %s AND equipment_id = %s
                         AND value_datetime >= %s AND value_datetime <= %s
                         AND value >= 0 AND value != -99
                         ORDER BY value_datetime ASC LIMIT 1) as first_value,
                        (SELECT value FROM client_datatable
                         WHERE source_id = %s AND value_name = 'kWh'
                         AND site_id = %s AND equipment_id = %s
                         AND value_datetime >= %s AND value_datetime <= %s
                         AND value >= 0 AND value != -99
                         ORDER BY value_datetime DESC LIMIT 1) as last_value
                    FROM client_datatable
                    WHERE source_id = %s
                        AND value_name = 'kWh'
                        AND site_id = %s
                        AND equipment_id = %s
                        AND value_datetime >= %s
                        AND value_datetime <= %s
                        AND value >= 0
                        AND value != -99
                """, [
                    source_id, siteid, equipment_id, start_datetime, end_datetime,
                    source_id, siteid, equipment_id, start_datetime, end_datetime,
                    source_id, siteid, equipment_id, start_datetime, end_datetime
                ])

                result = cursor.fetchone()

            # Calculate total kWh generated
            total_kwh_generated = None
            first_reading_datetime = None
            last_reading_datetime = None
            first_reading_value = None
            last_reading_value = None

            if result and result[0] and result[1] and result[2] is not None and result[3] is not None:
                first_reading_datetime = result[0].isoformat()
                last_reading_datetime = result[1].isoformat()
                first_reading_value = float(result[2])
                last_reading_value = float(result[3])
                total_kwh_generated = last_reading_value - first_reading_value
            else:
                logger.info(
                    f"No valid kWh data found for site {siteid}, equipment {equipment_id}, source {source_id} in current month"
                )

            # Check if total is negative and handle accordingly
            issue = False
            if total_kwh_generated is not None and total_kwh_generated < 0:
                issue = True
                total_kwh_generated = 0

            # Return data with additional metadata
            response_data = {
                "month_start": start_datetime.isoformat(),
                "current_datetime": end_datetime.isoformat(),
                "first_reading": {
                    "value": first_reading_value,
                    "datetime": first_reading_datetime,
                },
                "last_reading": {
                    "value": last_reading_value,
                    "datetime": last_reading_datetime,
                },
                "total_kwh_generated": total_kwh_generated,
                "issue": issue,
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                f"Error in monthly_kwh_generator for site {siteid}, equipment {equipment_id}: {str(e)}"
            )
            return Response(
                {"error": "An error occurred while fetching kWh data"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def monthly_engine_hours(request, siteid, equipment_id):
    """
    API for returning monthly engine hours data.
    Returns data from 1st of current month to current date/time for Engine Hours value_name.
    Calculates the difference to show total engine hours accumulated.
    """
    # Validate required parameters
    source_id = request.data.get("source_id")
    if not source_id:
        return Response(
            {"error": "source_id is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(request.requested_schema):
        try:
            # Get current datetime using Django's timezone-aware now()
            end_datetime = now()

            # Calculate start of current month (1st day at 00:00:00)
            start_datetime = end_datetime.replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )

            # Use optimized SQL query to get first and last readings
            from django.db import connection

            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        MIN(value_datetime) as first_datetime,
                        MAX(value_datetime) as last_datetime,
                        (SELECT value FROM client_datatable
                         WHERE source_id = %s AND value_name = 'Engine Hours'
                         AND site_id = %s AND equipment_id = %s
                         AND value_datetime >= %s AND value_datetime <= %s
                         AND value >= 0 AND value != -99
                         ORDER BY value_datetime ASC LIMIT 1) as first_value,
                        (SELECT value FROM client_datatable
                         WHERE source_id = %s AND value_name = 'Engine Hours'
                         AND site_id = %s AND equipment_id = %s
                         AND value_datetime >= %s AND value_datetime <= %s
                         AND value >= 0 AND value != -99
                         ORDER BY value_datetime DESC LIMIT 1) as last_value
                    FROM client_datatable
                    WHERE source_id = %s
                        AND value_name = 'Engine Hours'
                        AND site_id = %s
                        AND equipment_id = %s
                        AND value_datetime >= %s
                        AND value_datetime <= %s
                        AND value >= 0
                        AND value != -99
                """, [
                    source_id, siteid, equipment_id, start_datetime, end_datetime,
                    source_id, siteid, equipment_id, start_datetime, end_datetime,
                    source_id, siteid, equipment_id, start_datetime, end_datetime
                ])

                result = cursor.fetchone()

            # Calculate total engine hours accumulated
            total_engine_hours = None
            first_reading_datetime = None
            last_reading_datetime = None
            first_reading_value = None
            last_reading_value = None

            if result and result[0] and result[1] and result[2] is not None and result[3] is not None:
                first_reading_datetime = result[0].isoformat()
                last_reading_datetime = result[1].isoformat()
                first_reading_value = float(result[2])
                last_reading_value = float(result[3])
                total_engine_hours = last_reading_value - first_reading_value
            else:
                logger.info(
                    f"No valid Engine Hours data found for site {siteid}, equipment {equipment_id}, source {source_id} in current month"
                )

            # Check if total is negative and handle accordingly
            issue = False
            if total_engine_hours is not None and total_engine_hours < 0:
                issue = True
                total_engine_hours = 0

            # Return data with additional metadata
            response_data = {
                "month_start": start_datetime.isoformat(),
                "current_datetime": end_datetime.isoformat(),
                "first_reading": {
                    "value": first_reading_value,
                    "datetime": first_reading_datetime,
                },
                "last_reading": {
                    "value": last_reading_value,
                    "datetime": last_reading_datetime,
                },
                "total_engine_hours": total_engine_hours,
                "issue": issue,
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                f"Error in monthly_engine_hours for site {siteid}, equipment {equipment_id}: {str(e)}"
            )
            return Response(
                {"error": "An error occurred while fetching Engine Hours data"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def monthly_kWh_customer(request):
    """
    Returns total kWh for all equipment under a customer
    from 1st of current month to now.
    """
    source_id = request.data.get("source_id")
    if not source_id:
        return Response(
            {"error": "source_id is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    with schema_context(request.requested_schema):
        try:
            end_datetime = now()
            start_datetime = end_datetime.replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )
            # Use raw SQL with window functions for maximum performance
            from django.db import connection

            with connection.cursor() as cursor:
                # Single optimized query using window functions
                cursor.execute("""
                    WITH ranked_data AS (
                        SELECT
                            site_id,
                            equipment_id,
                            value,
                            value_datetime,
                            ROW_NUMBER() OVER (PARTITION BY site_id, equipment_id ORDER BY value_datetime ASC) as rn_first,
                            ROW_NUMBER() OVER (PARTITION BY site_id, equipment_id ORDER BY value_datetime DESC) as rn_last
                        FROM client_datatable
                        WHERE source_id = %s
                            AND value_name = 'kWh'
                            AND value_datetime >= %s
                            AND value_datetime <= %s
                            AND value >= 0
                            AND value != -99
                    ),
                    first_last AS (
                        SELECT
                            site_id,
                            equipment_id,
                            MAX(CASE WHEN rn_first = 1 THEN value END) as first_value,
                            MAX(CASE WHEN rn_last = 1 THEN value END) as last_value
                        FROM ranked_data
                        WHERE rn_first = 1 OR rn_last = 1
                        GROUP BY site_id, equipment_id
                    )
                    SELECT
                        site_id,
                        SUM(last_value - first_value) as site_total
                    FROM first_last
                    WHERE first_value IS NOT NULL AND last_value IS NOT NULL
                    GROUP BY site_id
                """, [source_id, start_datetime, end_datetime])

                # Fetch results
                site_results = cursor.fetchall()

            # Calculate totals
            total_kwh_generated = 0
            sites_data = {}
            issue = False

            for site_id, site_total in site_results:
                # Check if site total is negative
                if site_total < 0:
                    issue = True
                    site_total = 0

                total_kwh_generated += site_total
                sites_data[site_id] = {
                    "site_id": site_id,
                    "total_kwh_generated": site_total,
                }

            # Check if overall total is negative
            if total_kwh_generated < 0:
                issue = True
                total_kwh_generated = 0

            response_data = {
                "month_start": start_datetime.isoformat(),
                "current_datetime": end_datetime.isoformat(),
                "total_kwh_generated": total_kwh_generated,
                "sites": list(sites_data.values()),
                "issue": issue,
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                f"Error fetching monthly kWh for customer {request.requested_schema}: {str(e)}"
            )
            return Response(
                {"error": "An error occurred while fetching kWh data"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
