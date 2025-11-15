from rest_framework import serializers
from django.db import models
from .models import Vehicle,CameraInfo,CameraPictures

class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = '__all__'

class CameraInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CameraInfo
        fields = '__all__'

class CameraPicturesSerializer(serializers.ModelSerializer):
    class Meta:
        model = CameraPictures
        fields = ['id','createdAt','cameraName','truckId','pictureType', 'picturePath', 'pictureSize', 'detectedAs', 'videoExists','videoUrl']

# Effectively Using Django REST Framework Serializers
# https://testdriven.io/blog/drf-serializers/#custom-data-validation

# Nested relationships
# https://www.django-rest-framework.org/api-guide/relations/#nested-relationships
class CameraPicturesnestedSerializer(serializers.ModelSerializer):
    pictures = CameraPicturesSerializer(many=True, read_only=True)

    class Meta:
        model = CameraPictures
        fields = ['id','createdAt', 'truckId','pictureType', 'picturePath', 'pictureSize', 'detectedAs', 'videoExists','videoUrl']
{

}

