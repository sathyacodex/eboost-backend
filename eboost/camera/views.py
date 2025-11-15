import logging

from rest_framework import viewsets, permissions, generics
from .models import Vehicle, CameraInfo, CameraPictures
from .serializers import (
    VehicleSerializer,
    CameraPicturesSerializer,
    CameraInfoSerializer,
)
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework import status

from rest_framework.permissions import IsAuthenticated, IsAdminUser
from django_tenants.utils import schema_context

requreAuth = False

from client.serializers import (
    SitesInfoSerializer,
    DataTableSerializer,
    VictronDataSerializer,
    OverallDataTableValueSerializer,
)
from charger.serializers import ChargersSerializer

from rest_framework.decorators import (
    api_view,
    permission_classes,
)

## MODEL IMPORTS
from client.models import Sites

from client.models import Chargers, DataTable
from sharedapp.models import ChargerVendor
from tenant.models import Tenant

# django exceptions
from oauthapp.views import SchemaAccessPermission
from utils.functions import handle_customer_notfound
from utils.functions import unique_sorted_valuenames


# defaultCustomer = "vinfast"
@api_view(["GET"])
@handle_customer_notfound
# @permission_classes([IsAuthenticated, SchemaAccessPermission])
def list_vehicles(request, customerId):
    requested_schema = request.data
    with schema_context(customerId):
        tasks = Vehicle.objects.all()
        serializer = VehicleSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["POST"])
# @permission_classes([IsAuthenticated])
def create_vehicle(request, customerId):
    """API to collect and store Customer info in datatable"""
    res = request.data
    with schema_context(customerId):
        serializer = VehicleSerializer(data=res)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        elif serializer.errors:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@handle_customer_notfound
# @permission_classes([IsAuthenticated, SchemaAccessPermission])
def list_camera_info(request, customerId):
    requested_schema = request.data
    with schema_context(customerId):
        tasks = Vehicle.objects.all()
        serializer = CameraInfoSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["POST"])
# @permission_classes([IsAuthenticated])
def create_camera_info(request, customerId):
    """API to collect and store Customer info in datatable"""
    res = request.data
    with schema_context(customerId):
        serializer = CameraInfoSerializer(data=res)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        elif serializer.errors:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@handle_customer_notfound
# @permission_classes([IsAuthenticated, SchemaAccessPermission])
def list_camera_pictures(request, customerId):
    requested_schema = request.data
    with schema_context(customerId):
        tasks = CameraPictures.objects.all()
        serializer = CameraPicturesSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["GET"])
@handle_customer_notfound
# @permission_classes([IsAuthenticated, SchemaAccessPermission])
def list_camera_pictures_forDisplay(request, customerId, truckId):
    # //       # Days []
    # // # Records [
    # //     # id
    # //     # day
    # //     # dateTime
    # //     # snapshotHeight
    # //     # snapshotUrl
    # //     # videoUrl
    # // #
    with schema_context(customerId):
        tasks = CameraPictures.objects.filter(
            truckId__exact=truckId, pictureType__exact="snapshot"
        ).order_by("-createdAt")
        serializer = CameraPicturesSerializer(tasks, many=True)
        return Response(serializer.data)


@api_view(["POST"])
# @permission_classes([IsAuthenticated])
def create_camera_pictures(request, customerId):
    """API to collect and store Customer info in datatable"""
    res = request.data
    with schema_context(customerId):
        serializer = CameraPicturesSerializer(data=res)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        elif serializer.errors:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


def index(request):
    return HttpResponse("Camera views")
