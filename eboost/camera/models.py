from django.utils import timezone
from django.db import models

class Vehicle(models.Model):
    # rename to Site
    name = models.CharField(max_length=20, blank=True, null=True)
    customerName =models.CharField(max_length=20, blank=True, null=True)
    createdAt = models.DateTimeField(default=timezone.now)
    deleted = models.BooleanField(default = False)
    def __str__(self):
        return self.name

class CameraInfo(models.Model):
    # gives us details about the cameras
    vehicleId = models.IntegerField(default=0)  # we will join to Vehicle.id manually
    name = models.CharField(max_length=20, blank=True, null=True)
    truckId = models.CharField(max_length=20, blank=True, null=True)
    description = models.CharField(max_length=20, blank=True, null=True)
    brand = models.CharField(max_length=20, blank=True, null=True)
    modelnumber = models.CharField(max_length=20, blank=True, null=True)
    resolution   = models.CharField(max_length=20,blank=True, null=True)
    ipaddress = models.CharField(max_length=20 ,blank=True, null=True)
    username = models.CharField(max_length=20, blank=True, null=True)
    password = models.CharField(max_length=20,blank=True, null=True)
    url = models.CharField(default=False,blank=True, null=True)
    poe = models.BooleanField(default = False)
    createdAt = models.DateTimeField(default=timezone.now)
    deleted = models.BooleanField(default=False)
    def __str__(self):
        return self.name
class CameraPictures(models.Model):
    # gives us details about the pickers per camera per truck
    vehicleId = models.IntegerField(default=0)  # we will join to Vehicle.id manually
    truckId =  models.CharField(max_length=20, blank=True, null=True)
    cameraName = models.CharField(max_length=20, blank=True, null=True)
    pictureType = models.CharField(max_length=20, blank=True, null=True)
    picturePath = models.CharField(max_length=120, blank=True, null=True)
    pictureSize = models.IntegerField(default=0)
    displayIndex = models.IntegerField(default=0)
    detectedAs = models.CharField(max_length=20, blank=True, null=True)
    archived = models.BooleanField(default=False)
    videoExists = models.BooleanField(default=False)
    videoUrl = models.CharField(default=False, blank=True, null=True)
    createdAt = models.DateTimeField(default=timezone.now)
    deleted = models.BooleanField(default=False)



