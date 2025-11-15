from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
)
from utils.functions import flexible_permissions
from rest_framework.permissions import IsAuthenticated, IsAdminUser, AllowAny
from rest_framework.authentication import TokenAuthentication, SessionAuthentication
from django.http import HttpResponse
from loguru import logger

# models

from django.core.exceptions import ObjectDoesNotExist
from django_tenants.utils import schema_context, get_tenant_model

from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound
from tenant.models import Domain, Tenant
from tenant.serializers import CustomerinfoSerializer
from micro_apis.serializers import (
    BasicSiteSerializer,
    GeneralDetailsSerializer,
    GetGeneralDetailsSerializer,
)
from sharedapp.serializers import APIMetaDataSerializer
from client.models import Sites, GeneralDetails, Chargers, SiteLocations
from sharedapp.models import APIMetaData
from rest_framework import views

from client.serializers import (
    SiteLocationsSerializer,
    SitesSerializer,
    SitesLocationSerializerV1,
)
from charger.serializers import ChargersSerializer
from micro_apis.serializers import BasicSiteLocationSerializer
import dateutil.parser as dt
from datetime import timezone
import datetime
from datetime import datetime, timedelta
from math import radians, cos, sin, sqrt, atan2
from django.utils.timezone import now
import CONSTANTS
from django.db.models import Q
from client.models import Sites, DataTable
from dateutil.parser import parse
import uuid
import hashlib
import hmac
from django.conf import settings
import base64
import json
import pytz

utc = pytz.utc
pst = pytz.timezone("US/Pacific")



@api_view(["PATCH"])
def incharge_collector(request, siteid):
    """Lambda API which can write and update Incharge status of chosen fields in
    the serializer class. Updated every 15mins."""
    try:
        AttachedChargers_obj = Chargers.objects.filter(site_id=siteid)
    except ObjectDoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)
    for site_obj in AttachedChargers_obj:
        serializer = ChargersSerializer(site_obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    return Response(serializer.data, status=status.HTTP_201_CREATED)


# Add ADMIN token auth, use "customer_not_found" decorator,
@api_view(["PATCH"])
def update_site_location(request, customer, siteid):
    """Updated site location for sites which have a teltonika device attached. Updates
    location every 15 minutes from rms API from 'SiteGPSupdater' Lambda"""
    try:
        with schema_context(customer):
            location_obj = Sites.objects.get(id=siteid)
            serializer = SitesLocationSerializerV1(
                location_obj, data=request.data, partial=True
            )
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    except ObjectDoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)


@api_view(["GET", "POST"])
@handle_customer_notfound
@flexible_permissions([IsAdminUser])
def site_location_history(request, customer=None, siteid=None):
    """Gets all site location info for a site with a teltonika device attached"""
    if request.method == "GET":
        end_datetime = datetime.datetime.now(timezone.utc)
        # Default returns last 24hour data
        start_datetime = end_datetime - datetime.timedelta(hours=1)
        with schema_context(customer):
            if siteid:
                location_obj = SiteLocations.objects.filter(site_id=siteid).order_by(
                    "-datetime"
                )[:10]
            else:
                location_obj = SiteLocations.objects.all().order_by("-datetime")[:10]
            if not location_obj:
                return Response(status=status.HTTP_404_NOT_FOUND)
            serializer = SiteLocationsSerializer(location_obj, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
    if request.method == "POST":
        with schema_context(customer):
            serializer = SiteLocationsSerializer(data=request.data, many=False)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def customerinfo(request):
    """
    Function: customerinfo
    Def: Gets all customer details with their subdomain and customer id.
    """
    tenants = Tenant.objects.all()
    tenantinfo = CustomerinfoSerializer(tenants, many=True)
    return Response(tenantinfo.data)


"""
NOTE: We combined both authentication classes and permission classes as decorators.
There should be a valid Authorization token to get authenticated. Auth class could
be also SessionAuthentication with IsAdminUser permission if needed. 
NOTE: Its good *not to* give Admin permission for user token used for API access. 
Especially 'eboost-apiauth-acc' account never needs Admin permission as its for API auth.
"""


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def customer_site_info(request):
    """Gets all customer with their _basic_ Site info: id, name"""
    combined_data = []  # Tenant with its Site info
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            sites = Sites.objects.all()
            tenantinfo = CustomerinfoSerializer(instance=tenant).data
            siteinfo = BasicSiteSerializer(sites, many=True).data
            tenantinfo["sites"] = siteinfo
            combined_data.append(tenantinfo)
    return Response(combined_data)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def customer_site_details(request):
    """Gets all customer with all their Site details. I.e all fields"""
    combined_data = []  # Tenant with its Site info
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            sites = Sites.objects.all()
            tenantinfo = CustomerinfoSerializer(instance=tenant).data
            sitedetail = SitesSerializer(sites, many=True).data
            tenantinfo["sitedetails"] = sitedetail
            combined_data.append(tenantinfo)
    return Response(combined_data)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def generaldetails(request, siteid):
    """API for getting data under General tab from the django dashboard. Request needs subdomain"""
    try:
        with schema_context(request.requested_schema):
            task = GeneralDetails.objects.get(Truck_Siteid=siteid)
    except GeneralDetails.DoesNotExist:
        return Response(
            "GeneralDetails not found for this site", status=status.HTTP_404_NOT_FOUND
        )
    serializer = GetGeneralDetailsSerializer(task)
    return Response(serializer.data)


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def admin_generaldetails(request, customer, siteid):
    """API for getting data under General tab from Retool.
    Request needs must send to root rul (host).
    It tries to open a customer passed in the url path, if cannot (i.e schema does not exist), retrun 400
    """
    with schema_context(customer):
        try:
            task = GeneralDetails.objects.get(Truck_Siteid=siteid)
        except GeneralDetails.DoesNotExist:
            return Response(
                "GeneralDetails not found for this site",
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = GetGeneralDetailsSerializer(task)
        return Response(serializer.data)




@api_view(["POST"])
@handle_customer_notfound
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def add_generaldetails(request, customer):
    """Add/Edit GeneralDetails for getting data under General tab - For a site"""
    with schema_context(customer):
        try:
            gen_details = GeneralDetails.objects.get(
                Truck_Siteid=request.data["Truck_Siteid"]
            )
            serializer = GeneralDetailsSerializer(
                instance=gen_details, data=request.data
            )
            if serializer.is_valid():
                serializer.save()
                return Response(
                    {"status": "successfully updated!"}, status=status.HTTP_200_OK
                )
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except GeneralDetails.DoesNotExist:
            serializer = GeneralDetailsSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            elif serializer.errors:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["PATCH", "DELETE"])
@flexible_permissions([IsAuthenticated, SchemaAccessPermission])
def update_generaldetails(request):
    """Modify/update GeneralDetails for a site
    [*] PATCH is not used anymore to update records but with POST"""
    try:
        gen_details = GeneralDetails.objects.get(
            Truck_Siteid=request.data["TruckSiteid"]
        )
    except GeneralDetails.DoesNotExist:
        return Response(
            f"Site with siteid: {request.data['Truck_Siteid']} does not exist",
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "PATCH":
        serializer = GeneralDetailsSerializer(
            gen_details, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    elif request.method == "DELETE":
        gen_details.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@flexible_permissions([IsAuthenticated])
def permitted_customers(request):
    """Returns what 'schema' (permission) is attached to a user"""
    permitted_schema = request.user.schema
    if permitted_schema == "ALL":
        tenants = Tenant.objects.all()
        tenantinfo = CustomerinfoSerializer(tenants, many=True)
        return Response(tenantinfo.data)
    # If No schema/permission is added to custom:schema
    elif permitted_schema is None or permitted_schema == "":
        return Response(
            "No sites are added, contact e-Boost admin",
            status=status.HTTP_403_FORBIDDEN,
        )
    permitted_schema_list = permitted_schema.split(",")
    # Handling single 'customer' as 'schema_name' if not correct causes 'DoesNotExist' exception
    try:
        single_customer_obj = Tenant.objects.get(schema_name=permitted_schema_list[0])
    except Tenant.DoesNotExist:
        return Response(
            "Invalid permission/customer. Please contact e-Boost admin",
            status=status.HTTP_400_BAD_REQUEST,
        )
    tenantinfo = CustomerinfoSerializer(single_customer_obj, many=False)
    return Response(tenantinfo.data)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def cleanup_cookies(request):
    """Removes any leftover cookies of disabled/deleted users"""
    response = HttpResponse("Possible leftover Cookie removed!")
    response.delete_cookie("realm-accesstoken")
    response.delete_cookie("sessionid")
    return response


@api_view(["GET", "POST"])
@handle_customer_notfound
@flexible_permissions([IsAdminUser])
def populate_api_metadata(request, source_name):
    """Gets data from a source and writes to APIMeta table for lookups"""
    if request.method == "POST":
        instance, created = APIMetaData.objects.update_or_create(
            source_name=source_name, defaults=request.data
        )
        status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response("Ok", status=status_code)
    elif request.method == "GET":
        try:
            task = APIMetaData.objects.get(source_name=source_name)
            serializer = APIMetaDataSerializer(task)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except ObjectDoesNotExist:
            return Response(
                "source_name does not exist",
                status=status.HTTP_400_BAD_REQUEST,
            )


class GlobalAPIDataView(views.APIView):
    """
    GET: API data with a given 'source_name'
    POST: Create/update a new data with a given 'source_name'
    """

    def get(self, request, source_name):
        """
        Returns data for given 'source_name'
        """
        tasks = APIMetaData.objects.get(source_name=source_name)
        serializer = APIMetaDataSerializer(tasks, many=False)
        return Response(serializer.data)

    def post(self, request, source_name):
        """
        Create/update a new data with a given 'source_name'
        """
        payload = request.data
        payload["source_name"] = source_name

        # Try to find existing tag with the same name
        try:
            tasks = APIMetaData.objects.get(source_name=source_name)

            serializer = APIMetaDataSerializer(tasks, data=payload)
        except APIMetaData.DoesNotExist:
            # Tag doesn't exist, create a new one
            serializer = APIMetaDataSerializer(data=payload)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

def generate_secure_token(schema, site_id, start_date, end_date, expires_in_days=30):
    """
    Generate a secure JWT-like token for accessing location history
    """
    # Create payload with expiration and nonce
    payload = {
        'schema': schema,
        'site_id': site_id,
        'start_date': start_date.isoformat() if isinstance(start_date, datetime) else start_date,
        'end_date': end_date.isoformat() if isinstance(end_date, datetime) else end_date,
        'expires_at': (now() + timedelta(days=expires_in_days)).isoformat(),
        'nonce': str(uuid.uuid4())  # Prevent replay attacks
    }
    
    # Convert to JSON and encode to base64
    payload_json = json.dumps(payload, sort_keys=True)
    payload_b64 = base64.b64encode(payload_json.encode()).decode()
    
    # Create HMAC signature using secret key
    secret_key = CONSTANTS.LOCATION_HISTORY_SECRET_KEY
    signature = hmac.new(
        secret_key.encode(),
        payload_b64.encode(),
        hashlib.sha256
    ).hexdigest()
    
    # Combine payload and signature
    token = f"{payload_b64}.{signature}"
    return token

# # Haversine distance in meters
def haversine(coord1, coord2):
    R = 6371000  # Earth radius in meters
    lat1, lon1 = radians(coord1["latitude"]), radians(coord1["longitude"])
    lat2, lon2 = radians(coord2["latitude"]), radians(coord2["longitude"])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c


# Format location object safely
def format_location(loc):
    if loc is None:
        return {"address": None, "coordinates": None, "datetime": None}

    address = None
    if hasattr(loc, "address") and isinstance(loc.address, dict):
        results = loc.address.get("results")
        if results and isinstance(results, list) and len(results) > 0:
            raw_address = results[0].get("formatted_address", "")
            if raw_address:
                cleaned = (
                    raw_address.replace("undefined, ", "")
                    .replace(", undefined", "")
                    .replace("undefined", "")
                    .strip(", ")
                )
                address = cleaned

    coord = get_valid_coordinates(loc)
    time = loc.datetime.strftime("%Y-%m-%d %H:%M:%S") if hasattr(loc, "datetime") else None
    return {"address": address, "coordinates": coord, "datetime": time}


# Safely extract valid coordinates
def get_valid_coordinates(loc):
    if (
        loc is not None
        and hasattr(loc, "coordinates")
        and isinstance(loc.coordinates, list)
        and len(loc.coordinates) > 0
        and isinstance(loc.coordinates[0], dict)
        and "latitude" in loc.coordinates[0]
        and "longitude" in loc.coordinates[0]
    ):
        return loc.coordinates[0]
    return None



def site_location_report(customers, site_ids=None):
    TenantModel = get_tenant_model()

    if "ALL" in customers:
        tenant_schemas = TenantModel.objects.exclude(schema_name="public").values_list(
            "schema_name", flat=True
        )
    else:
        tenant_schemas = customers

    report = {}

    for schema in tenant_schemas:
        try:
            with schema_context(schema):
                sites_query = Sites.objects.all()
                if site_ids:
                    sites_query = sites_query.filter(id__in=site_ids)

                schema_data = []

                for site in sites_query:
                    last_24h = now() - timedelta(hours=24)
                    locations = list(
                        SiteLocations.objects.filter(
                            site=site, datetime__gte=last_24h
                        ).order_by("datetime")
                    )

                    if not locations:
                        # No data in last 24 hours
                        latest = (
                            SiteLocations.objects.filter(site=site)
                            .order_by("-datetime")
                            .first()
                        )
                        coord_latest = get_valid_coordinates(latest)
                        if not coord_latest:
                            continue
                        current = format_location(latest)
                        schema_data.append(
                            {
                                "site_id": site.id,
                                "site_details": {
                                    "id": site.id,
                                    "name": site.name,
                                    "bp_siteinfo": site.bp_siteinfo or {},
                                },
                                "location_data": {
                                    "site": site.name,
                                    "customer": schema,
                                    "current_location": current["address"],
                                    "previous_location": "",
                                    "end_date": current["datetime"],
                                    "start_date": "",
                                    "movement": "--",
                                    "current_coordinates": current["coordinates"],
                                    "previous_coordinates": None,
                                    "history":"--",
                                },
                            }
                        )
                        continue

                    latest_location = locations[-1]
                    oldest_location = locations[0]

                    coord_latest = get_valid_coordinates(latest_location)
                    coord_oldest = get_valid_coordinates(oldest_location)

                    if not coord_latest or not coord_oldest:
                        continue

                    distance = haversine(coord_latest, coord_oldest)

                    if distance >= 100:
                        start_location = oldest_location
                    else:
                        start_location = None
                        for i in range(len(locations) - 2, -1, -1):
                            coord = get_valid_coordinates(locations[i])
                            if coord:
                                dist = haversine(coord_latest, coord)
                                if dist >= 100:
                                    start_location = locations[i]
                                    break
                        if not start_location:
                            start_location = oldest_location

                    current = format_location(latest_location)
                    previous = format_location(start_location)
                    movement = "Yes" if distance >= 100 else "No"
                    # Generate Excel file URL
                    
                    domainUrl = CONSTANTS.DOMAIN_URL
                    
                    ## SECURE TOKEN GENERATION ## Generate secure JWT-like token containing all parameters
                    secure_token = generate_secure_token(
                        schema=schema, 
                        site_id=site.id, 
                        start_date=last_24h, 
                        end_date=now(), 
                        expires_in_days=30  # Token valid for 30 days
                    )
                    
                    # Create secure history link with token
                    history_link = f"{domainUrl}/microapi/vehicle_location_history/{secure_token}/"
                
                    # if movement == "Yes":
                    #     history_link = f"{domainUrl}/microapi/generate_location_history/{schema}/{site.id}/?start_date={last_24h.strftime('%Y-%m-%d %H:%M')}&end_date={now().strftime('%Y-%m-%d %H:%M')}"
                    # else:
                    #     # history_link = "--"
                    #     history_link = f"{domainUrl}/microapi/generate_location_history/{schema}/{site.id}/?start_date={last_24h.strftime('%Y-%m-%d %H:%M')}&end_date={now().strftime('%Y-%m-%d %H:%M')}"
                   
                    schema_data.append(
                        {
                            "site_id": site.id,
                            "site_details": {
                                "id": site.id,
                                "name": site.name,
                                "bp_siteinfo": site.bp_siteinfo or {},
                            },
                            "location_data": {
                                "site": site.name,
                                "customer": schema,
                                "current_location": current["address"],
                                "previous_location": previous["address"],
                                "end_date": current["datetime"],
                                "start_date": previous["datetime"],
                                "movement": movement,
                                "current_coordinates": current["coordinates"],
                                "previous_coordinates": previous["coordinates"],
                                "history": history_link
                            },
                        }
                    )

                report[schema] = schema_data

        except Exception as e:
            print(e, "Exception")
            report[schema] = {"error": str(e)}

    return [report]


@api_view(["GET"])
@handle_customer_notfound
@flexible_permissions([IsAdminUser])
def customer_site_locations(request):
    """
    Returns all Sites locations of a customer..
    """
    combined_data = []  # Tenant with its Site info
    tenants = Tenant.objects.all()
    for tenant in tenants:
        schema_name = tenant.schema_name
        with schema_context(schema_name):
            tasks = Sites.objects.values("location", "id", "teltonika_info")
            serializer = BasicSiteLocationSerializer(tasks, many=True)
            combined_data.append({schema_name: serializer.data})
    return Response(combined_data, 200)


def clean_location(location):
    if not location:
        return ""

    # Split by comma, strip each part, remove undefined entries
    parts = [part.strip() for part in location.split(",")]
    cleaned_parts = [part for part in parts if part.lower() != "undefined"]

    # Join back with commas
    return ", ".join(cleaned_parts)

def verify_secure_token(token):
    """
    Verify and decode a secure token
    Returns the payload if valid, None if invalid
    """
    try:
        # Split token into payload and signature
        payload_b64, signature = token.split('.')
        
        # Verify signature using secret key from constants
        secret_key = CONSTANTS.LOCATION_HISTORY_SECRET_KEY
        expected_signature = hmac.new(
            secret_key.encode(),
            payload_b64.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Use constant-time comparison to prevent timing attacks
        if not hmac.compare_digest(signature, expected_signature):
            return None
        
        # Decode payload
        payload_json = base64.b64decode(payload_b64).decode()
        payload = json.loads(payload_json)
        
        # Check expiration
        expires_at = datetime.fromisoformat(payload['expires_at'])
        if now() > expires_at:
            return None
            
        return payload
        
    except (ValueError, KeyError, json.JSONDecodeError, TypeError):
        return None

@api_view(["GET"])
def vehicle_location_history_download_page(request, token):
    """
    Display a webpage with data table and inline CSV download functionality
    Using JWT-like signed token for authentication
    """
    try:
        # Verify the secure token first
        payload = verify_secure_token(token)
        if not payload:
            return HttpResponse("""
                <!DOCTYPE html>
                <html>
                <head>
                    <title>Access Denied</title>
                    <style>
                        body {{ font-family: Arial, sans-serif; text-align: center; margin: 50px; }}
                        .error {{ color: #dc3545; background: #f8d7da; padding: 20px; border-radius: 5px; }}
                    </style>
                </head>
                <body>
                    <div class="error">
                        <h2>Access Denied</h2>
                        <p>The access link is either invalid, expired, or has been tampered with.</p>
                        <p>Please request a new location history report.</p>
                    </div>
                </body>
                </html>
            """, content_type="text/html", status=403)
        
        # Extract parameters from verified token
        customer = payload['schema']
        siteid = payload['site_id']
        start_date = payload['start_date']
        end_date = payload['end_date']
       
        # Use your existing function - just pass the extracted parameters
        return generate_html_page(customer, siteid, start_date, end_date)

    except Exception as e:
        return Response(
            {"error": f"Failed to load download page: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

def get_location_data(customer, siteid, start_date=None, end_date=None):
    """
    Shared function to fetch and process location data
    """
    with schema_context(customer):
        # Get site object
        try:
            site = Sites.objects.get(id=siteid)
        except Sites.DoesNotExist:
            raise ValueError("Site not found")

        # Use provided dates or default to last 24 hours
        end_datetime = parse(end_date) if end_date else now()
        start_datetime = parse(start_date) if start_date else end_datetime - timedelta(hours=24)

        locations = SiteLocations.objects.filter(
            site_id=siteid, datetime__gte=start_datetime, datetime__lte=end_datetime
        ).order_by("-datetime")

        # Process data
        table_data = []
        for index, loc in enumerate(locations, 1):
            # Extract location address
            location_address = ""
            if hasattr(loc, "address") and loc.address:
                if isinstance(loc.address, dict):
                    if "results" in loc.address and loc.address["results"]:
                        location_address = loc.address["results"][0].get(
                            "formatted_address", ""
                        )
                    elif "formatted_address" in loc.address:
                        location_address = loc.address["formatted_address"]
                elif isinstance(loc.address, str):
                    location_address = loc.address

            # formatted_time = (
            #     loc.datetime.strftime("%Y-%m-%d %H:%M:%S") if loc.datetime else ""
            # )
            # #convert to PST
            # pst = pytz.timezone("US/Pacific")
            # formatted_time = pst.localize(parse(formatted_time))
            if loc.datetime:
                dt = loc.datetime
                # If naive datetime, assume it's UTC
                if dt.tzinfo is None:
                    dt = utc.localize(dt)
                # Convert to PST
                pst_time = dt.astimezone(pst)
                formatted_time = pst_time.strftime("%Y-%m-%d %H:%M:%S")
            else:
                formatted_time = ""
            location_address = clean_location(location_address)

            table_data.append(
                {
                    "record_id": index,
                    "time": formatted_time,
                    "location": location_address,
                }
            )

        return site, table_data


def generate_html_page(customer, siteid, start_date=None, end_date=None):
    """
    Generate HTML page with embedded CSV data
    """
    try:
        site, table_data = get_location_data(customer, siteid, start_date, end_date)
       
        start_date = parse(start_date).strftime("%Y-%m-%d") if start_date else ""
        end_date = parse(end_date).strftime("%Y-%m-%d") if end_date else ""
        # Generate table rows HTML
        table_rows = ""
        if table_data:
            for row in table_data:
                table_rows += f"""
                <tr>
                    <td>{row['record_id']}</td>
                    <td>{row['time']}</td>
                    <td>{row['location']}</td>
                </tr>
                """
        else:
            table_rows = '<tr><td colspan="3" style="text-align: center; color: #999;">No data available for the last 24 hours</td></tr>'

        # Convert data to CSV format for JavaScript
        csv_data = "Record Id,Time (PST),Location\\n"
        for row in table_data:
            # Escape quotes and newlines for CSV format
            location = row["location"].replace('"', '""')
            csv_data += f'{row["record_id"]},"{row["time"]}","{location}"\\n'

     

        # Return HTML page with embedded CSV data
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Location History - {site.name}</title>
            <style>
                body {{ 
                    font-family: Arial, sans-serif; 
                    margin: 20px; 
                    background-color: #f5f5f5;
                }}
                .container {{ 
                    max-width: 1000px; 
                    margin: 0 auto; 
                    background-color: white;
                    padding: 30px;
                    border-radius: 8px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                }}
                .header {{
                    text-align: center;
                    margin-bottom: 15px;
                    border-bottom: 2px solid #007bff;                        
                }}
                .download-btn {{ 
                    background-color: #28a745; 
                    color: white; 
                    padding: 12px 24px; 
                    text-decoration: none; 
                    border-radius: 5px; 
                    display: inline-block;
                    font-weight: bold;
                    border: none;
                    cursor: pointer;
                }}
                .download-btn:hover {{ background-color: #218838; }}
               
                table {{
                    width: 100%;
                    border-collapse: collapse;
                    margin: 20px 0;
                }}
                th, td {{
                    border: 1px solid #ddd;
                    padding: 12px;
                    text-align: left;
                }}
                th {{
                    background-color: #007bff;
                    color: white;
                    font-weight: bold;
                }}
                tr:nth-child(even) {{
                    background-color: #f2f2f2;
                }}
                tr:hover {{
                    background-color: #e8f4f8;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Location History</h1>                  
                    <h2>Site: {site.name}</h2>
                </div>      
                
                <div class="info">
                    <p><strong>Data Period:</strong> {start_date} to {end_date}</p>

                </div>     
               
                <div style="text-align: center;">
                    {f'<button onclick="downloadCSV()" class="download-btn">Download as CSV</button>' if table_data else ''}
                </div>                    
               
                <table>
                    <thead>
                        <tr>
                            <th>Record Id</th>
                            <th>Time (PST)</th>
                            <th>Location</th>
                        </tr>
                    </thead>
                    <tbody>
                        {table_rows}
                    </tbody>
                </table>
                
                <div style="text-align: center; margin-top: 30px;">
                    {f'<button onclick="downloadCSV()" class="download-btn">Download as CSV</button>' if table_data else ''}
                </div>
                
                <script>
                // Embed CSV data directly in the page
                const csvData = `{csv_data}`;
                
                function downloadCSV() {{
                    // Create blob and download directly without server request
                    const blob = new Blob([csvData], {{ type: 'text/csv' }});
                    const url = window.URL.createObjectURL(blob);
                    const link = document.createElement('a');
                    link.href = url;
                    link.download = 'location_history_{site.name}_{now().strftime("%Y%m%d_%H%M%S")}.csv';
                    document.body.appendChild(link);
                    link.click();
                    document.body.removeChild(link);
                    window.URL.revokeObjectURL(url);
                }}
                </script>
            </div>
        </body>
        </html>
        """

        return HttpResponse(html_content, content_type="text/html")

    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_404_NOT_FOUND)




def fuel_consumption_report(customers, site_ids=None):
    """
    Fetch fuel consumption data for generating fuel consumption reports.
    Returns separate response for each site within each schema.

    Args:
        customers: List of customer schema names or ["ALL"] for all customers
        site_ids: Optional list of site IDs to filter by

    Returns:
        list: List of individual site reports, each containing schema info and site-specific data
    """
    TenantModel = get_tenant_model()

    logger.info("Starting fuel consumption report generation")

    # Determine which tenant schemas to process
    if "ALL" in customers:
        tenant_schemas = TenantModel.objects.exclude(schema_name="public").values_list(
            "schema_name", flat=True
        )
        logger.info(f"Processing ALL schemas, found {len(tenant_schemas)} schemas")
    else:
        tenant_schemas = customers
        logger.info(f"Processing specific schemas: {tenant_schemas}")

    site_reports = []

    # Using 983 hours for local testing (change to 24 for production)
    last_period = now() - timedelta(hours=1000)
    logger.info(f"Report period: Last 983 hours from {last_period}")

    for schema in tenant_schemas:
        logger.info(f"Processing schema: {schema}")

        try:
            with schema_context(schema):
                # Get sites query
                sites_query = Sites.objects.all()
                if site_ids:
                    sites_query = sites_query.filter(id__in=site_ids)
                    logger.debug(f"Filtering by site_ids: {site_ids}")

                sites_count = sites_query.count()
                logger.info(f"Found {sites_count} sites in schema '{schema}'")

                if sites_count == 0:
                    logger.warning(f"No sites found in schema '{schema}'")
                    continue

                # Process each site and create individual report
                for site in sites_query:
                    try:
                        logger.debug(f"Processing site {site.id} in schema '{schema}'")

                        # Get fuel data for this site in the specified period
                        if schema == "bchydro":
                            # For bchydro, filter by source_id = "BCH-Fuel"
                            fuel_data = list(
                                DataTable.objects.filter(
                                    site=site,
                                    value_datetime__gte=last_period,
                                    source_id="BCH-Fuel",
                                    value_name__in=[
                                        "Fuel Level",
                                        "Fuel Level %",
                                        "Fuel Level (%)",
                                        "kWh",
                                    ],
                                ).order_by("value_datetime")
                            )
                            logger.debug(
                                f"BCHydro site {site.id}: Found {len(fuel_data)} data points with source_id 'BCH-Fuel'"
                            )
                        else:
                            # For all other schemas, use the original filter
                            fuel_data = list(
                                DataTable.objects.filter(
                                    site=site,
                                    value_datetime__gte=last_period,
                                    value_name__in=[
                                        "Fuel Level",
                                        "Fuel Level %",
                                        "Fuel Level (%)",
                                        "kWh",
                                    ],
                                ).order_by("value_datetime")
                            )
                            logger.debug(
                                f"Site {site.id}: Found {len(fuel_data)} data points"
                            )

                        # Separate fuel level and kWh data
                        fuel_level_records = []
                        kwh_records = []

                        for record in fuel_data:
                            if record.value is not None:
                                record_data = {
                                    "datetime": record.value_datetime,
                                    "value": float(record.value),
                                    "equipment_id": getattr(
                                        record, "equipment_id", None
                                    ),
                                    "equipment_name": getattr(
                                        record, "equipment_name", None
                                    ),
                                }

                                if record.value_name in [
                                    "Fuel Level",
                                    "Fuel Level %",
                                    "Fuel Level (%)",
                                ]:
                                    fuel_level_records.append(record_data)
                                elif record.value_name == "kWh":
                                    kwh_records.append(record_data)

                        logger.debug(
                            f"Site {site.id}: {len(fuel_level_records)} fuel records, {len(kwh_records)} kWh records"
                        )

                        # Calculate fuel consumption
                        total_fuel_consumed = 0
                        fuel_consumption_details = []

                        if len(fuel_level_records) >= 2:
                            for i in range(1, len(fuel_level_records)):
                                prev_reading = fuel_level_records[i - 1]
                                curr_reading = fuel_level_records[i]

                                difference = (
                                    prev_reading["value"] - curr_reading["value"]
                                )

                                if difference > 0:
                                    # Normal consumption
                                    total_fuel_consumed += difference
                                    fuel_consumption_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_level": prev_reading["value"],
                                            "to_level": curr_reading["value"],
                                            "consumed": round(difference, 2),
                                            "type": "consumption",
                                        }
                                    )
                                elif difference < 0:
                                    # Fuel was refilled
                                    fuel_consumption_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_level": prev_reading["value"],
                                            "to_level": curr_reading["value"],
                                            "refilled": round(abs(difference), 2),
                                            "type": "refill",
                                        }
                                    )
                                else:  # difference == 0
                                    # No change in fuel level
                                    fuel_consumption_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_level": prev_reading["value"],
                                            "to_level": curr_reading["value"],
                                            "change": 0,
                                            "type": "no_change",
                                        }
                                    )

                        # Calculate kWh generation using same logic as fuel
                        total_kwh_generated = 0
                        kwh_generation_details = []

                        if len(kwh_records) >= 2:
                            for i in range(1, len(kwh_records)):
                                prev_reading = kwh_records[i - 1]
                                curr_reading = kwh_records[i]

                                difference = (
                                    curr_reading["value"] - prev_reading["value"]
                                )

                                if difference > 0:
                                    # Normal generation
                                    total_kwh_generated += difference
                                    kwh_generation_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_reading": prev_reading["value"],
                                            "to_reading": curr_reading["value"],
                                            "generated": round(difference, 2),
                                            "type": "generation",
                                        }
                                    )
                                elif difference < 0:
                                    # Negative difference (meter reset or issue)
                                    kwh_generation_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_reading": prev_reading["value"],
                                            "to_reading": curr_reading["value"],
                                            "difference": round(difference, 2),
                                            "type": "meter_reset_or_issue",
                                        }
                                    )
                                else:  # difference == 0
                                    # No change in kWh reading
                                    kwh_generation_details.append(
                                        {
                                            "from_time": prev_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "to_time": curr_reading[
                                                "datetime"
                                            ].strftime("%Y-%m-%d %H:%M:%S"),
                                            "from_reading": prev_reading["value"],
                                            "to_reading": curr_reading["value"],
                                            "change": 0,
                                            "type": "no_change",
                                        }
                                    )

                        # Create individual site report
                        site_report = {
                            "schema_name": schema,
                            "site_id": site.id,
                            "site_name": getattr(site, "name", f"Site {site.id}"),
                            "report_period": f"Last 983 hours from {last_period.strftime('%Y-%m-%d %H:%M:%S')}",
                            "generated_at": now().strftime("%Y-%m-%d %H:%M:%S"),
                            "fuel_consumption": {
                                "total_consumed": round(total_fuel_consumed, 2),
                                "unit": "liters",
                                "fuel_readings_count": len(fuel_level_records),
                                "consumption_events": len(
                                    [
                                        d
                                        for d in fuel_consumption_details
                                        if d.get("type") == "consumption"
                                    ]
                                ),
                                "refill_events": len(
                                    [
                                        d
                                        for d in fuel_consumption_details
                                        if d.get("type") == "refill"
                                    ]
                                ),
                                "no_change_events": len(
                                    [
                                        d
                                        for d in fuel_consumption_details
                                        if d.get("type") == "no_change"
                                    ]
                                ),
                            },
                            "kwh_generation": {
                                "total_generated": round(total_kwh_generated, 2),
                                "unit": "kWh",
                                "kwh_readings_count": len(kwh_records),
                                "generation_events": len(
                                    [
                                        d
                                        for d in kwh_generation_details
                                        if d.get("type") == "generation"
                                    ]
                                ),
                                "meter_issues": len(
                                    [
                                        d
                                        for d in kwh_generation_details
                                        if d.get("type") == "meter_reset_or_issue"
                                    ]
                                ),
                                "no_change_events": len(
                                    [
                                        d
                                        for d in kwh_generation_details
                                        if d.get("type") == "no_change"
                                    ]
                                ),
                            },
                            "data_summary": {
                                "total_data_points": len(fuel_data),
                                "fuel_level_points": len(fuel_level_records),
                                "kwh_points": len(kwh_records),
                                "has_fuel_data": len(fuel_level_records) > 0,
                                "has_kwh_data": len(kwh_records) > 0,
                            },
                        }

                        site_reports.append(site_report)

                        logger.info(
                            f"Processed site {site.id} ({getattr(site, 'name', 'Unknown')}): "
                            f"Fuel: {total_fuel_consumed:.2f}L, kWh: {total_kwh_generated:.2f}"
                        )

                    except Exception as site_error:
                        logger.error(
                            f"Error processing site {site.id} in schema '{schema}': {str(site_error)}"
                        )

                        # Add error report for this site
                        error_report = {
                            "schema_name": schema,
                            "site_id": site.id,
                            "site_name": getattr(site, "name", f"Site {site.id}"),
                            "error": str(site_error),
                            "generated_at": now().strftime("%Y-%m-%d %H:%M:%S"),
                        }
                        site_reports.append(error_report)

        except Exception as schema_error:
            logger.error(f"Error processing schema '{schema}': {str(schema_error)}")

            # Add schema-level error report
            schema_error_report = {
                "schema_name": schema,
                "error": str(schema_error),
                "generated_at": now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            site_reports.append(schema_error_report)

    # Log summary
    successful_reports = [r for r in site_reports if "error" not in r]
    error_reports = [r for r in site_reports if "error" in r]

    logger.success(
        f"Fuel consumption report completed: {len(successful_reports)} successful, {len(error_reports)} errors"
    )

    if error_reports:
        logger.warning(f"Sites with errors: {len(error_reports)}")

    # Log sites with actual data
    sites_with_data = [
        r
        for r in successful_reports
        if (
            r.get("fuel_consumption", {}).get("total_consumed", 0) > 0
            or r.get("kwh_generation", {}).get("total_generated", 0) > 0
        )
    ]

    logger.info(f"Sites with actual fuel/kWh data: {len(sites_with_data)}")

    return site_reports


def get_sites_by_schema(site_reports):
    """
    Helper function to group the individual site reports back by schema if needed
    """
    grouped = {}

    for report in site_reports:
        schema = report.get("schema_name")
        if schema not in grouped:
            grouped[schema] = []
        grouped[schema].append(report)

    logger.debug(f"Grouped reports by schema: {list(grouped.keys())}")
    return grouped


def get_schema_totals(site_reports):
    """
    Helper function to get total fuel consumption and kWh generation per schema
    """
    schema_totals = {}

    for report in site_reports:
        schema = report.get("schema_name")
        if "error" in report:
            continue

        if schema not in schema_totals:
            schema_totals[schema] = {
                "total_fuel_consumed": 0,
                "total_kwh_generated": 0,
                "site_count": 0,
            }

        schema_totals[schema]["total_fuel_consumed"] += report.get(
            "fuel_consumption", {}
        ).get("total_consumed", 0)
        schema_totals[schema]["total_kwh_generated"] += report.get(
            "kwh_generation", {}
        ).get("total_generated", 0)
        schema_totals[schema]["site_count"] += 1

    logger.debug(f"Schema totals calculated for {len(schema_totals)} schemas")
    return schema_totals


def transform_to_simple_array(
    data,
    custom_logo=None,
    schedule=None,
    template_type=None,
    pioneer_logo=None,
    report_name="FuelConsumptionReport",
    titletext="Fuel Consumption Report",
    filter_customer_type=None,
):
    """
    Transform to simple array format for Carbone.
    Now matches the signature pattern and data structure of other payload functions.

    Returns:
        dict: Payload with data structure matching Carbone template expectations
    """
    logger.debug("Transforming site reports to simple array format for Carbone")

    # Define headers for the table
    headers = [
        {"name": "DEVICE"},
        {"name": "KWH GENERATED"},
        {"name": "FUEL CONSUMED (Gallons)"},
        {"name": "KWH / FUEL CONSUMED"},
    ]

    # Transform data to match template structure: {d.data[i].values[j].value}
    transformed_data = []

    for report in data:
        if "error" in report:
            logger.debug(
                f"Skipping error report for {report.get('schema_name')}-{report.get('site_id')}"
            )
            continue

        device = report.get("site_name", f"Site {report.get('site_id', 'Unknown')}")
        kwh_generated = report.get("kwh_generation", {}).get("total_generated", 0)
        fuel_consumed_liters = report.get("fuel_consumption", {}).get(
            "total_consumed", 0
        )
        fuel_consumed_gallons = fuel_consumed_liters * 0.264172

        kwh_per_fuel = (
            kwh_generated / fuel_consumed_gallons if fuel_consumed_gallons > 0 else 0.0
        )

        # Structure data to match template: {d.data[i].values[j].value}
        row_data = {
            "values": [
                {"value": device},
                {"value": round(kwh_generated, 2)},
                {"value": round(fuel_consumed_gallons, 2)},
                {"value": round(kwh_per_fuel, 2)},
            ]
        }

        transformed_data.append(row_data)

    # Sort by device name (first value in each row)
    transformed_data.sort(key=lambda x: x["values"][0]["value"])

    # Return as payload with the transformed structure
    payload = {
        "custom_logo": custom_logo or "",
        "pioneer_logo": pioneer_logo or "",
        "report_title": titletext or "Fuel Consumption Report",
        "report_date": now().strftime("%B %d, %Y"),
        "report_period": data[0].get("report_period", "") if data else "",
        "reportDateTime": now().strftime("%B %d, %Y"),
        "headers": headers,
        "data": transformed_data,  # Now matches {d.data[i].values[j].value} structure
    }

    logger.info(
        f"Transformed {len(transformed_data)} site reports to Carbone template format"
    )
    return payload
