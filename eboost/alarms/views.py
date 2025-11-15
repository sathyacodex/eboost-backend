from django.http import HttpResponse, JsonResponse
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django_tenants.utils import schema_context
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from utils.functions import flexible_permissions
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q
from django.utils.dateparse import parse_datetime
import math


from .serializers import EventSerializer
from tenant.models import Tenant

# django exceptions
from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound
from .models import Event

requreAuth = False

from rest_framework.decorators import (
    api_view,
)


def index(request):
    return HttpResponse("Camera views")


def isValidCustomer(request):
    customer = request.data.get("customer", "Missing")
    for tenant in Tenant.get_tenants_cached():
        schema_name = tenant.schema_name
        if schema_name == customer:
            break
    else:
        return True, customer
    return False, customer


@api_view(["POST"])
def create_event(request):
    print("create_event:start")
    error, customer = isValidCustomer(request)
    if error:
        return Response(
            f"Invalid customer=[{customer}]",
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    print("create_event:middle")
    with schema_context(customer):
        serializer = EventSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            print("create_event:done")
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_422_UNPROCESSABLE_ENTITY)


@api_view(["GET"])
def getDomainList(request):
    ret = [tenant.schema_name for tenant in Tenant.objects.all()]
    return JsonResponse(ret, safe=False, status=status.HTTP_200_OK)


@api_view(["GET"])
def getDomainFull(request):
    ret = [tenant.as_dict() for tenant in Tenant.objects.all()]
    return JsonResponse(ret, safe=False, status=status.HTTP_200_OK)


class EventsPagination(PageNumberPagination):
    page_size_query_param = "page_size"
    page_size = 50
    max_page_size = 200


from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Q
from django.utils.dateparse import parse_datetime
import math


@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def get_all_events(request):
    """
    Returns paginated and filtered events data via POST request.

    Request Body Example:
    {
        "page": 1,
        "page_size": 50,
        "filters": {
            "device_types": ["TYPE1", "TYPE2"],
            "locations": ["LOC1", "LOC2"],
            "systems": ["SYS1", "SYS2"],
            "message_search": "error",
            "start_date": "2024-01-01T00:00:00Z",
            "end_date": "2024-12-31T23:59:59Z"
        }
    }
    """
    requested_schema = request.requested_schema

    # Get request data
    data = request.data

    # Extract pagination parameters
    page = data.get("page", 1)
    page_size = data.get("page_size", 50)

    # Validate pagination parameters
    try:
        page = int(page)
        if page < 1:
            page = 1
    except (ValueError, TypeError):
        page = 1

    try:
        page_size = int(page_size)
        if page_size > 200:
            page_size = 200
        elif page_size < 1:
            page_size = 50
    except (ValueError, TypeError):
        page_size = 50

    # Get filters
    filters = data.get("filters", {})

    with schema_context(requested_schema):
        # Start with all events
        queryset = Event.objects.all()

        # Apply array filters with OR logic within each filter type
        device_types = filters.get("device_types", [])
        if device_types and isinstance(device_types, list) and len(device_types) > 0:
            # Filter for any of the specified device types
            device_q = Q()
            for device_type in device_types:
                if device_type:  # Skip empty strings
                    device_q |= Q(deviceType__icontains=device_type)
            if device_q:
                queryset = queryset.filter(device_q)

        locations = filters.get("locations", [])
        if locations and isinstance(locations, list) and len(locations) > 0:
            # Filter for any of the specified locations
            location_q = Q()
            for location in locations:
                if location:  # Skip empty strings
                    location_q |= Q(location__icontains=location)
            if location_q:
                queryset = queryset.filter(location_q)

        systems = filters.get("systems", [])
        if systems and isinstance(systems, list) and len(systems) > 0:
            # Filter for any of the specified systems
            system_q = Q()
            for system in systems:
                if system:  # Skip empty strings
                    system_q |= Q(system__icontains=system)
            if system_q:
                queryset = queryset.filter(system_q)

        # Message search (single value)
        message_search = filters.get("message_search")
        if message_search:
            queryset = queryset.filter(
                Q(message__icontains=message_search)
                | Q(messagebody__icontains=message_search)
            )

        # Date range filters
        start_date = filters.get("start_date")
        if start_date:
            try:
                start_datetime = parse_datetime(start_date)
                if start_datetime:
                    queryset = queryset.filter(datetime__gte=start_datetime)
            except (ValueError, TypeError):
                pass

        end_date = filters.get("end_date")
        if end_date:
            try:
                end_datetime = parse_datetime(end_date)
                if end_datetime:
                    queryset = queryset.filter(datetime__lte=end_datetime)
            except (ValueError, TypeError):
                pass

        # Order by datetime (most recent first)
        queryset = queryset.order_by("-datetime")

        # Calculate pagination manually
        total_count = queryset.count()
        total_pages = math.ceil(total_count / page_size)

        # Calculate offset
        offset = (page - 1) * page_size
        paginated_queryset = queryset[offset : offset + page_size]

        # Serialize the data
        serializer = EventSerializer(paginated_queryset, many=True)

        # Build pagination URLs (optional for POST, but can be useful)
        base_url = request.build_absolute_uri().split("?")[0]

        # Next page info
        next_url = None
        if page < total_pages:
            next_page_data = data.copy()
            next_page_data["page"] = page + 1
            # You could include next_page_data in response instead of URL for POST

        # Previous page info
        previous_url = None
        if page > 1:
            prev_page_data = data.copy()
            prev_page_data["page"] = page - 1
            # You could include prev_page_data in response instead of URL for POST

        # Return paginated response
        return Response(
            {
                "results": serializer.data,
                "count": total_count,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
                "next": next_url,
                "previous": previous_url,
                # Optional: Include the filter data for reference
                "applied_filters": filters,
            }
        )


# Alternative version with exact match instead of icontains
@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def get_all_events(request):
    """
    Version with exact matching instead of icontains for better performance
    """
    requested_schema = request.requested_schema
    data = request.data

    # Extract pagination parameters (same as above)
    page = data.get("page", 1)
    page_size = data.get("page_size", 50)

    # Validate pagination (same validation logic as above)
    try:
        page = int(page)
        if page < 1:
            page = 1
    except (ValueError, TypeError):
        page = 1

    try:
        page_size = int(page_size)
        if page_size > 200:
            page_size = 200
        elif page_size < 1:
            page_size = 50
    except (ValueError, TypeError):
        page_size = 50

    filters = data.get("filters", {})

    with schema_context(requested_schema):
        queryset = Event.objects.all()

        # Exact match filters for better performance
        device_types = filters.get("device_types", [])
        if device_types and isinstance(device_types, list) and len(device_types) > 0:
            # Remove empty strings and filter
            device_types = [dt for dt in device_types if dt]
            if device_types:
                queryset = queryset.filter(deviceType__in=device_types)

        locations = filters.get("locations", [])
        if locations and isinstance(locations, list) and len(locations) > 0:
            locations = [loc for loc in locations if loc]
            if locations:
                queryset = queryset.filter(location__in=locations)

        systems = filters.get("systems", [])
        if systems and isinstance(systems, list) and len(systems) > 0:
            systems = [sys for sys in systems if sys]
            if systems:
                queryset = queryset.filter(system__in=systems)

        # Message search still uses icontains for flexibility
        message_search = filters.get("message_search")
        if message_search:
            queryset = queryset.filter(
                Q(message__icontains=message_search)
                | Q(messagebody__icontains=message_search)
            )

        # Date filters (same as above)
        start_date = filters.get("start_date")
        if start_date:
            try:
                start_datetime = parse_datetime(start_date)
                if start_datetime:
                    queryset = queryset.filter(datetime__gte=start_datetime)
            except (ValueError, TypeError):
                pass

        end_date = filters.get("end_date")
        if end_date:
            try:
                end_datetime = parse_datetime(end_date)
                if end_datetime:
                    queryset = queryset.filter(datetime__lte=end_datetime)
            except (ValueError, TypeError):
                pass

        # Rest of the logic same as above...
        queryset = queryset.order_by("-datetime")

        total_count = queryset.count()
        total_pages = math.ceil(total_count / page_size)
        offset = (page - 1) * page_size
        paginated_queryset = queryset[offset : offset + page_size]

        serializer = EventSerializer(paginated_queryset, many=True)

        return Response(
            {
                "results": serializer.data,
                "count": total_count,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
                "applied_filters": filters,
            }
        )


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def get_filter_options(request):
    """
    Returns available filter options for events.
    This endpoint provides distinct values for device_type, location, and system
    to populate filter dropdowns in the frontend.
    """
    requested_schema = request.requested_schema

    with schema_context(requested_schema):
        # Get distinct values for each filter field
        device_types = (
            Event.objects.values_list("deviceType", flat=True)
            .distinct()
            .order_by("deviceType")
        )
        locations = (
            Event.objects.values_list("location", flat=True)
            .distinct()
            .order_by("location")
        )
        systems = (
            Event.objects.values_list("system", flat=True).distinct().order_by("system")
        )

        # Filter out None/null values and empty strings
        device_types = [dt for dt in device_types if dt and dt.strip()]
        locations = [loc for loc in locations if loc and loc.strip()]
        systems = [sys for sys in systems if sys and sys.strip()]

        return Response(
            {
                "device_types": list(device_types),
                "locations": list(locations),
                "systems": list(systems),
            }
        )
