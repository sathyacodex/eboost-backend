# from django.db.models.signals import post_save
# from django.dispatch import receiver
# from django.db import connection
# from django_tenants.utils import schema_context
# from tenant.models import Tenant
# import logging
#
# logger = logging.getLogger(__name__)
#
#
# @receiver(post_save, sender=Tenant)
# def setup_tenant_triggers_and_backfill(sender, instance, created, **kwargs):
#     """
#     Automatically setup latest equipment values table and triggers
#     when a new tenant is created via the addtenant API
#     """
#     if created and instance.schema_name != "public":
#         logger.info(
#             f"🏗️ Auto-setting up latest equipment values for new tenant: {instance.schema_name}"
#         )
#
#         try:
#             # Wait for the tenant schema to be fully created
#             with schema_context(instance.schema_name):
#                 with connection.cursor() as cursor:
#                     # 1. Drop any existing materialized view (cleanup)
#                     cursor.execute(
#                         """
#                         DROP MATERIALIZED VIEW IF EXISTS latest_equipment_values CASCADE;
#                     """
#                     )
#
#                     # 2. Create the latest equipment values table
#                     cursor.execute(
#                         """
#                         CREATE TABLE IF NOT EXISTS latest_equipment_values (
#                             id SERIAL PRIMARY KEY,
#                             site_id INTEGER NOT NULL,
#                             equipment_id INTEGER NOT NULL,
#                             value_name TEXT NOT NULL,
#                             value FLOAT,
#                             value_datetime TIMESTAMPTZ,
#                             value_type VARCHAR(50),
#                             source_id VARCHAR(50),
#                             equipment_name VARCHAR(50),
#                             UNIQUE(site_id, equipment_id, value_name)
#                         );
#                     """
#                     )
#
#                     # 3. Create trigger function
#                     cursor.execute(
#                         """
#                         CREATE OR REPLACE FUNCTION update_latest_equipment_values()
#                         RETURNS TRIGGER AS $$
#                         BEGIN
#                             INSERT INTO latest_equipment_values
#                             (site_id, equipment_id, value_name, value,
#                              value_datetime, value_type, source_id, equipment_name)
#                             VALUES (
#                                 NEW.site_id, NEW.equipment_id, NEW.value_name, NEW.value,
#                                 NEW.value_datetime, NEW.value_type, NEW.source_id, NEW.equipment_name
#                             )
#                             ON CONFLICT (site_id, equipment_id, value_name)
#                             DO UPDATE SET
#                                 value = EXCLUDED.value,
#                                 value_datetime = EXCLUDED.value_datetime,
#                                 value_type = EXCLUDED.value_type,
#                                 source_id = EXCLUDED.source_id,
#                                 equipment_name = EXCLUDED.equipment_name;
#                             RETURN NEW;
#                         END;
#                         $$ LANGUAGE plpgsql;
#                     """
#                     )
#
#                     # 4. Create trigger
#                     cursor.execute(
#                         """
#                         DROP TRIGGER IF EXISTS trg_update_latest_values ON client_datatable;
#                         CREATE TRIGGER trg_update_latest_values
#                         AFTER INSERT OR UPDATE ON client_datatable
#                         FOR EACH ROW
#                         WHEN (NEW.equipment_id IS NOT NULL)
#                         EXECUTE FUNCTION update_latest_equipment_values();
#                     """
#                     )
#
#                     # 5. Backfill existing data (if any exists)
#                     # Check if client_datatable exists first
#                     cursor.execute(
#                         """
#                         SELECT EXISTS (
#                             SELECT FROM information_schema.tables
#                             WHERE table_name = 'client_datatable'
#                         );
#                     """
#                     )
#
#                     if cursor.fetchone()[0]:  # Table exists
#                         cursor.execute(
#                             """
#                             INSERT INTO latest_equipment_values
#                             (site_id, equipment_id, value_name, value,
#                              value_datetime, value_type, source_id, equipment_name)
#                             SELECT
#                                 site_id, equipment_id, value_name, value,
#                                 value_datetime, value_type, source_id, equipment_name
#                             FROM (
#                                 SELECT
#                                     *,
#                                     ROW_NUMBER() OVER (
#                                         PARTITION BY site_id, equipment_id, value_name
#                                         ORDER BY value_datetime DESC
#                                     ) as rn
#                                 FROM client_datatable
#                                 WHERE equipment_id IS NOT NULL
#                             ) t
#                             WHERE rn = 1
#                             ON CONFLICT DO NOTHING;
#                         """
#                         )
#
#                         # Get count for logging
#                         cursor.execute("SELECT COUNT(*) FROM latest_equipment_values;")
#                         count = cursor.fetchone()[0]
#                         logger.info(
#                             f"✅ Successfully set up latest equipment values for {instance.schema_name} with {count} records"
#                         )
#                     else:
#                         logger.info(
#                             f"✅ Successfully set up latest equipment values structure for {instance.schema_name} (no data to backfill yet)"
#                         )
#
#         except Exception as e:
#             logger.error(
#                 f"❌ Failed to setup latest equipment values for {instance.schema_name}: {str(e)}"
#             )
#             # Log the error but don't raise it to avoid breaking tenant creation
#             # You might want to send an alert or notification here
