from rest_framework import serializers
from client.models import Sites, GeneralDetails


class BasicSiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sites
        fields = ["id", "name"]


class BasicSiteLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sites
        fields = ["id","location", "teltonika_info"]

        
class GeneralDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = GeneralDetails
        fields = "__all__"


class GetGeneralDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = GeneralDetails
        fields = [
            "Truck_Siteid",
            "Truck_Type",
            "Truck_GenerationCapacity",
            "Truck_GeneratorType",
            "Truck_Level3Charger",
            "Truck_Level2Charger",
            "Truck_PropaneCapacity",
            "Truck_ImageUrl",
        ]
