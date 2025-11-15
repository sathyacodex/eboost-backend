from django.contrib import admin
from client.models import GeneralDetails
from .models import ChargerVendor

admin.site.register(ChargerVendor)
admin.site.register(GeneralDetails)
