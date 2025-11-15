from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("client", "0026_remove_datatable_site_eqname_eqid_src_idx"),
    ]

    operations = [
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS site_eqname_eqid_src_idx ON client_datatable (site_id, equipment_id, equipment_name, source_id)",
            "DROP INDEX IF EXISTS site_eqname_eqid_src_idx",
        )
    ]
