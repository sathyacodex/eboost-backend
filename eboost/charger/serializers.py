from rest_framework import serializers
from charger.models import Session
from charger.models import Connector
from client.models import Chargers
from utils.functions import get_nested_value


class ChargersSerializer(serializers.ModelSerializer):
    """Serializer for Chargers stored in for a site"""

    class Meta:
        model = Chargers
        depth = 1
        fields = [
            "id",
            "charger_title",
            "charger_model",
            "serial_number",
            "station_id",
            "station_name",
            "api_source",
            "extra_data",
        ]

class ChargersSerializerV2(serializers.ModelSerializer):
    """Serializer for Chargers stored in for a site returning site id"""

    class Meta:
        model = Chargers
        depth = 1
        fields = [
            "id",
            "charger_title",
            "charger_model",
            "serial_number",
            "station_id",
            "station_name",
            "api_source",
            "extra_data",
            "site_id"
        ]


class SessionSerializer(serializers.ModelSerializer):
    """eDRV data serialzier"""

    class Meta:
        model = Session
        fields = "__all__"
        depth = 1


class SessionSerializerV2(serializers.ModelSerializer):
    """eDRV Session data serialzier"""

    def to_internal_value(self, data):
        """Modifies incoming data (like a tranform function) and passes to 'create' method"""
        session_id = get_nested_value(data, ["data", "_id"])
        connector = get_nested_value(data, ["data", "connector"])
        status = get_nested_value(data, ["data", "status"])
        event_time = data.get("createdAt")
        cost = get_nested_value(data, ["data", "cost"])
        metrics = get_nested_value(data, ["data", "metrics"])
        energy_report = get_nested_value(data, ["data", "energy_report"])
        charging_activity = get_nested_value(data, ["data", "charging_activity"])
        charger = data.get("charger_id")  # FK to charger

        internal_value = super().to_internal_value(
            {
                "session_id": session_id,
                "connector": connector,
                "status": status,
                "event_time": event_time,
                "cost": cost,
                "metrics": metrics,
                "charger": charger,
                "energy_report": energy_report,
                "charging_activity": charging_activity,
            }
        )

        return internal_value

    class Meta:
        fields = "__all__"
        model = Session


class ConnectorSerializer(serializers.ModelSerializer):
    """Connector serilaizer for eDRV charger events"""

    def to_internal_value(self, data):
        """Modifies incoming data (like a tranform function) and passes to 'create' method"""
        charger = data.get("charger_id")
        name = get_nested_value(data, ["data", "name"])
        location = get_nested_value(data, ["data", "location"])
        endpoint = get_nested_value(data, ["data", "endpoint"])
        connectors = get_nested_value(data, ["data", "connectors"])
        event_time = data.get("createdAt")

        internal_value = super().to_internal_value(
            {
                "charger": charger,
                "name": name,
                "location": location,
                "endpoint": endpoint,
                "event_time": event_time,
                "connectors": connectors,
            }
        )
        return internal_value

    class Meta:
        model = Connector
        fields = "__all__"

#serializer for customer level connector details(charger status along with session)
class ConnectorSerializerV3(serializers.ModelSerializer):
    """Connector serializer for eDRV charger events"""

    siteId = serializers.SerializerMethodField()

    def to_internal_value(self, data):
        """Modifies incoming data (like a transform function) and passes to 'create' method"""
        charger_id = data.get("charger_id")
        try:
            # Retrieve the Charger object based on the ID
            charger = Chargers.objects.get(id=charger_id)
        except Chargers.DoesNotExist:
            raise serializers.ValidationError({"charger_id": "Invalid charger_id provided."})

        name = get_nested_value(data, ["data", "name"])
        location = get_nested_value(data, ["data", "location"])
        endpoint = get_nested_value(data, ["data", "endpoint"])
        connectors = get_nested_value(data, ["data", "connectors"])
        event_time = data.get("createdAt")

        # Create the dictionary to pass to create
        internal_value = {
            "charger": charger,
            "name": name,
            "location": location,
            "endpoint": endpoint,
            "event_time": event_time,
            "connectors": connectors,
        }
        return internal_value

    def create(self, validated_data):
        """Overrides the create method to handle the full charger object"""
        # Save the Connector instance with the charger object directly
        return Connector.objects.create(**validated_data)

    def get_siteId(self, obj):
        """Gets the site ID from the related Charger object"""
        return obj.charger.site_id if obj.charger else None

    class Meta:
        model = Connector
        fields = "__all__"
        extra_fields = ["siteId"]  # Include the custom siteId field
