from rest_framework import serializers
from alertman.models import Alerts, Records


class AlertsSerializer(serializers.ModelSerializer):
    """Model serilaizer for all alerts CRUD ops"""

    class Meta:
        model = Alerts
        fields = "__all__"


class RecordSerializer(serializers.ModelSerializer):
    """Serializer for keeping all alert records"""

    class Meta:
        model = Records
        fields = "__all__"
