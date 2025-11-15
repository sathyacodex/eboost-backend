from rest_framework import serializers

from .models import TelemetryTopics, TelemetryPayloads


class TelemetryTopicsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelemetryTopics
        fields = ["id", "customer_name", "topic","site_id","generator_name", "timestamp"]

class TelemetryPayloadsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelemetryPayloads
        fields = "__all__"