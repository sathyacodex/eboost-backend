# management/commands/disable_latest_values_trigger.py
from django.core.management.base import BaseCommand
from django.db import connection
from django_tenants.utils import get_tenant_model, schema_context

class Command(BaseCommand):
    help = "Disable the latest equipment values trigger for all tenants"

    def handle(self, *args, **options):
        TenantModel = get_tenant_model()

        for tenant in TenantModel.objects.exclude(schema_name="public"):
            with schema_context(tenant.schema_name):
                with connection.cursor() as cursor:
                    cursor.execute("""
                        DROP TRIGGER IF EXISTS trg_update_latest_values ON client_datatable;
                        DROP FUNCTION IF EXISTS update_latest_equipment_values;
                    """)
                self.stdout.write(self.style.SUCCESS(f"Disabled trigger for {tenant.schema_name}"))
