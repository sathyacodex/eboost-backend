from rest_framework import serializers
from sharedapp.models import APIMetaData
from sharedapp.models import ReportTemplate

class APIMetaDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = APIMetaData
        fields = "__all__"

class ReportsTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportTemplate
        fields = "__all__"
