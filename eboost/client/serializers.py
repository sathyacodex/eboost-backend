from rest_framework import serializers
from client.models import (
    Sites,
    DataTable,
    InchargeData,
    SiteLocations
)

from django.db.models import Max


class SitesSerializer(serializers.ModelSerializer):
    """For Admin, to Serialize all Site info"""

    class Meta:
        model = Sites
        fields = "__all__"

class SiteLocationsSerializer(serializers.ModelSerializer):
    """Serializer for  all Site Location info"""
    class Meta:
        model = SiteLocations
        fields = "__all__"

class SitesInfoSerializer(serializers.ModelSerializer):
    """To display info to Users logged into dashboard"""

    class Meta:
        model = Sites
        exclude = ["bp_siteinfo", "victron_id", "teltonika_info"]


class SitesLocationSerializerV1(serializers.ModelSerializer):
    """Used by services Just to read/update location info"""

    class Meta:
        model = Sites
        fields = ["id", "name", "location"]


# TODO: Use exlude fields over fields
class DataTableSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataTable
        fields = [
            "value_datetime",
            "value_name",
            "value",
            "value_type",
            "equipment_name",
            "equipment_id",
        ]


class WholeDataTableSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataTable
        fields = "__all__"


class VictronDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataTable
        fields = "__all__"


class OverallDataTableValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataTable
        fields = ["value_name", "value_type", "source_id"]


class InchargeDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = InchargeData
        fields = "__all__"


class SiteEquipmentSerializer(serializers.ModelSerializer):
    """Just returns equipment related info"""

    equipment_id = serializers.IntegerField(required=False, allow_null=False)
    equipment_name = serializers.CharField(required=False, allow_null=False)

    class Meta:
        model = DataTable
        fields = ["equipment_name", "equipment_id", "source_id"]


