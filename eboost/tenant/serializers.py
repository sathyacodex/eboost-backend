from rest_framework import serializers
from tenant.models import Tenant, LocalUserAccounts


class CustomerinfoSerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source="schema_name")

    class Meta:
        model = Tenant
        exclude = ["id", "schema_name"]


class LocalUserAccountsSerializer(serializers.ModelSerializer):
    """Serializes user info related fields"""

    # schema MUST be a read-only field as Admin should change it.
    permitted_customers = serializers.CharField(source="schema", read_only=True)
    email = serializers.EmailField(read_only=True)

    class Meta:
        model = LocalUserAccounts
        fields = ["first_name", "show_intro", "permitted_customers", "email", "last_login", "show_intro"]
