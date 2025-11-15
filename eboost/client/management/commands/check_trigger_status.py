# management/commands/check_trigger_status.py
from django.core.management.base import BaseCommand
from django.db import connection
from django_tenants.utils import get_tenant_model, schema_context
from django.apps import apps
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Check the status of latest_equipment_values triggers across all tenants"

    def add_arguments(self, parser):
        parser.add_argument(
            "--schema-name",
            type=str,
            help="Check only specific tenant schema",
        )
        parser.add_argument(
            "--verbose",
            action="store_true",
            help="Show detailed information",
        )

    def handle(self, *args, **options):
        apps.check_apps_ready()

        TenantModel = get_tenant_model()
        schema_name = options["schema_name"]
        verbose = options["verbose"]

        tenants = TenantModel.objects.exclude(schema_name="public")
        if schema_name:
            tenants = tenants.filter(schema_name=schema_name)

        self.stdout.write("\n🔍 Checking trigger status across tenants...\n")

        for tenant in tenants:
            with schema_context(tenant.schema_name):
                try:
                    with connection.cursor() as cursor:
                        # Check if trigger exists
                        cursor.execute(
                            """
                            SELECT tgname, tgenabled 
                            FROM pg_trigger 
                            WHERE tgname = 'trg_update_latest_values';
                        """
                        )
                        trigger = cursor.fetchone()

                        # Check if function exists
                        cursor.execute(
                            """
                            SELECT proname 
                            FROM pg_proc 
                            WHERE proname = 'update_latest_equipment_values';
                        """
                        )
                        function = cursor.fetchone()

                        # Check table status
                        cursor.execute(
                            """
                            SELECT 
                                COUNT(*) as record_count,
                                MIN(value_datetime) as oldest_record,
                                MAX(value_datetime) as newest_record
                            FROM latest_equipment_values;
                        """
                        )
                        try:
                            table_stats = cursor.fetchone()
                        except:
                            table_stats = (0, None, None)

                        # Check client_datatable exists
                        cursor.execute(
                            """
                            SELECT EXISTS (
                                SELECT FROM information_schema.tables 
                                WHERE table_name = 'client_datatable'
                            );
                        """
                        )
                        has_client_data = cursor.fetchone()[0]

                        # Prepare output
                        status = "✅" if trigger and function else "❌"

                        self.stdout.write(
                            f"{status} Tenant: {tenant.schema_name:<20} | "
                            f"Trigger: {'Present' if trigger else 'Missing':<10} | "
                            f"Function: {'Present' if function else 'Missing':<10} | "
                            f"Records: {table_stats[0]:<6}"
                        )

                        if verbose:
                            if trigger:
                                self.stdout.write(f"    - Trigger Status: {trigger[1]}")
                            if function:
                                self.stdout.write("    - Function exists")
                            if table_stats[0] > 0:
                                self.stdout.write(
                                    f"    - Oldest Record: {table_stats[1]}"
                                )
                                self.stdout.write(
                                    f"    - Newest Record: {table_stats[2]}"
                                )
                            self.stdout.write(
                                f"    - client_datatable exists: {has_client_data}"
                            )

                except Exception as e:
                    self.stdout.write(
                        f"❌ Tenant: {tenant.schema_name:<20} | "
                        f"Error: {str(e)[:50]}..."
                    )
                    if verbose:
                        self.stdout.write(f"    - Full error: {str(e)}")

        self.stdout.write("\n🏁 Check complete\n")
