from rest_framework import serializers
from client.models import (
    Sites
)
from micro_apis.serializers import BasicSiteSerializer
from maintenance.models import Tickets,Register
from django.db.models import Max

class RegisterSerializer(serializers.ModelSerializer):
    """ Register serializer """
    class Meta:
        model = Register
        fields = "__all__"
class TicketsSerializer(serializers.ModelSerializer):
    site = BasicSiteSerializer(read_only=True)
    maint_register = RegisterSerializer(read_only=True)
    
    def to_internal_value(self, data):
        ticket_id = data.pop("ticket_id", None)  # ticket_id may or may not be provided
        site_id = data.pop("ticket_cf_site549576")
        status = data.pop("ticket_status")
        ticket_type = data.pop("ticket_cf_ticket_type")
        maint_resgister_id = data.pop("ticket_cf_register_id")

        # Check if ticket_id is None, and generate it if necessary
        if ticket_id is None:
            # Generate ticket_id based on the highest existing ticket_id + 1
            max_ticket_id = Tickets.objects.aggregate(Max('ticket_id'))['ticket_id__max']
            ticket_id = (max_ticket_id or 0) + 1  # Increment the max_ticket_id by 1

        internal_value = {
            "ticket_id": ticket_id,
            "site_id": site_id,
            "data": data,
            "status": status,
            "ticket_type":ticket_type,
            "maint_register_id": maint_resgister_id
        }
        return internal_value
    
    def create(self, validated_data):
        """Override the create method to handle ticket creation"""
        return Tickets.objects.create(**validated_data)
    
    class Meta:
        model = Tickets
        fields = "__all__"
        read_only_fields = ['ticket_id']


