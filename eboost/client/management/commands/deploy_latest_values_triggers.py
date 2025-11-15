# management/commands/deploy_latest_values_triggers.py
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django_tenants.utils import get_tenant_model, schema_context
import logging
from django.db.utils import OperationalError


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Deploy triggers for latest equipment values (specific tenant or all tenants)"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--schema-name",
            type=str,
            required=False,
            help="Deploy for specific tenant (if not provided, deploys to all tenants)",
        )
        parser.add_argument(
            "--skip-existing",
            action="store_true",
            help="Skip if triggers already exist",
        )

    def handle(self, *args, **options):
        schema_name = options["schema_name"]

        if schema_name:
            # Deploy to specific tenant
            self.deploy_to_tenant(schema_name, options)
        else:
            # Deploy to all tenants
            TenantModel = get_tenant_model()
            tenants = TenantModel.objects.exclude(schema_name="public")

            logger.info(f"🚀 Deploying to {tenants.count()} tenants...")

            for tenant in tenants:
                self.deploy_to_tenant(tenant.schema_name, options)

    def deploy_to_tenant(self, schema_name, options):
        """Deploy triggers to a specific tenant"""
        logger.info(f"🚀 Deploying for {schema_name}...")

        try:
            with schema_context(schema_name), transaction.atomic():
                with connection.cursor() as cursor:
                    # 1. Verify source table exists (critical safety check)
                    if not self._table_exists(cursor, "client_datatable"):
                        logger.info(f"🟡 client_datatable not found in {schema_name}")
                        return

                    # 2. Skip if triggers exist and --skip-existing
                    if options["skip_existing"] and self._trigger_exists(cursor):
                        logger.info(f"⏩ Triggers exist in {schema_name} (skipping)")
                        return

                    # 3. Create destination table
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS latest_equipment_values (
                            id SERIAL PRIMARY KEY,
                            site_id INTEGER NOT NULL,
                            equipment_id INTEGER NOT NULL,
                            value_name TEXT NOT NULL,
                            value FLOAT,
                            value_datetime TIMESTAMPTZ,
                            value_type VARCHAR(50),
                            source_id VARCHAR(50),
                            equipment_name VARCHAR(50),
                            UNIQUE(site_id, equipment_id, value_name)
                        );
                    """
                    )

                    # 4. Create/replace trigger function
                    cursor.execute(
                        """
                        CREATE OR REPLACE FUNCTION update_latest_equipment_values()
                        RETURNS TRIGGER AS $$
                        BEGIN
                            INSERT INTO latest_equipment_values
                            (site_id, equipment_id, value_name, value, 
                             value_datetime, value_type, source_id, equipment_name)
                            VALUES (
                                NEW.site_id, NEW.equipment_id, NEW.value_name, NEW.value,
                                NEW.value_datetime, NEW.value_type, NEW.source_id, NEW.equipment_name
                            )
                            ON CONFLICT (site_id, equipment_id, value_name)
                            DO UPDATE SET
                                value = EXCLUDED.value,
                                value_datetime = EXCLUDED.value_datetime,
                                value_type = EXCLUDED.value_type,
                                source_id = EXCLUDED.source_id,
                                equipment_name = EXCLUDED.equipment_name
                            WHERE EXCLUDED.value_datetime > latest_equipment_values.value_datetime;
                            
                            RETURN NEW;
                        END;
                        $$ LANGUAGE plpgsql;
                    """
                    )

                    # 5. Create trigger
                    cursor.execute(
                        """
                        DROP TRIGGER IF EXISTS trg_update_latest_values ON client_datatable;
                        CREATE TRIGGER trg_update_latest_values
                        AFTER INSERT OR UPDATE ON client_datatable
                        FOR EACH ROW
                        WHEN (NEW.equipment_id IS NOT NULL)
                        EXECUTE FUNCTION update_latest_equipment_values();
                    """
                    )

                    # 6. Backfill data if table is empty
                    cursor.execute("SELECT COUNT(*) FROM latest_equipment_values;")
                    current_count = cursor.fetchone()[0]

                    if current_count == 0:
                        logger.info(f"🔄 Backfilling data for {schema_name}...")
                        cursor.execute(
                            """
                            INSERT INTO latest_equipment_values
                            (site_id, equipment_id, value_name, value, 
                             value_datetime, value_type, source_id, equipment_name)
                            SELECT 
                                site_id, equipment_id, value_name, value,
                                value_datetime, value_type, source_id, equipment_name
                            FROM (
                                SELECT 
                                    *,
                                    ROW_NUMBER() OVER (
                                        PARTITION BY site_id, equipment_id, value_name 
                                        ORDER BY value_datetime DESC
                                    ) as rn
                                FROM client_datatable
                                WHERE equipment_id IS NOT NULL
                            ) t
                            WHERE rn = 1
                            ON CONFLICT DO NOTHING;
                        """
                        )

                        cursor.execute("SELECT COUNT(*) FROM latest_equipment_values;")
                        new_count = cursor.fetchone()[0]
                        logger.info(
                            f"📊 Backfilled {new_count} records for {schema_name}"
                        )
                    else:
                        logger.info(
                            f"📊 {schema_name} already has {current_count} records, skipping backfill"
                        )

                    logger.info(f"✅ Successfully deployed for {schema_name}")

        except OperationalError as e:
            logger.error(f"🔴 Database error in {schema_name}: {str(e)}")
        except Exception as e:
            logger.error(
                f"🔴 Unexpected error in {schema_name}: {str(e)}", exc_info=True
            )

    def _table_exists(self, cursor, table_name):
        """Check if table exists in current schema"""
        cursor.execute("SELECT to_regclass(%s)", [table_name])
        return cursor.fetchone()[0] is not None

    def _trigger_exists(self, cursor):
        """Check if trigger already exists"""
        cursor.execute(
            """
            SELECT 1 FROM pg_trigger 
            WHERE tgname = 'trg_update_latest_values'
            LIMIT 1;
        """
        )
        return cursor.fetchone() is not None
