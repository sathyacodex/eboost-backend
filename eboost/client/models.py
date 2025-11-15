from django.db import models
from django.contrib.postgres.fields import ArrayField
from sharedapp.models import ChargerVendor
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator


import pytz

TIMEZONES = tuple(zip(pytz.all_timezones, pytz.all_timezones))

"""
NOTE: It is *not recommended* to use Tenant model as FK in any model of any apps due
to the issue explained here: https://github.com/sequoia-at/eboost-multitenant-system/issues/25
If needed, use 'schema_context' from django-tenants to access any model for a schema like
we did here: https://github.com/sequoia-at/eboost-multitenant-system/commit/de0ce8585ad110e05da4874020fd31d2c9660ff7#diff-46bc7f28dee77ea6b014cd425399d31e76986c6f061d26f866221f813e3c4a96R81
"""


class Sites(models.Model):
    id = models.AutoField(
        primary_key=True, db_index=True
    )  # Primary key is indexed by default
    name = models.CharField(
        max_length=100, null=True, unique=True
    )  # Unique creates an index
    bp_siteinfo = models.JSONField(null=True, blank=True, default=None)
    teltonika_info = models.JSONField(null=True, blank=True)  # Frequently queried
    description = models.TextField(null=True, blank=True)
    location = models.JSONField(null=True, blank=True)  # Frequently queried
    victron_link = models.URLField(max_length=200, null=True, blank=True)
    victron_id = models.IntegerField(
        null=True
    )  # Useful for lookups involving victron_id
    communication_link = models.URLField(max_length=200, null=True, blank=True)
    preferences = models.JSONField(null=True, blank=True)

    def __str__(self):
        return f"{self.name}"

    class Meta:
        verbose_name_plural = "Sites"
        verbose_name = "Sites"
        indexes = [
            models.Index(fields=["id"])
            #     models.Index(
            #         fields=["name"]
            #     ),  # Explicit index (redundant with unique=True)
            #     models.Index(
            #         fields=["teltonika_info"]
            #     ),  # Indexing frequent queries on teltonika_info
            #     models.Index(fields=["location"]),  # Index for frequent location queries
            #     models.Index(
            #         fields=["victron_id"]
            #     ),  # Speeds up queries involving victron_id
        ]


class SiteLocations(models.Model):
    teltonika_device = models.JSONField(null=True, blank=True)
    datetime = models.DateTimeField(null=True, blank=True)
    site = models.ForeignKey(
        Sites, on_delete=models.CASCADE, related_name="site_locations"
    )
    coordinates = models.JSONField(null=True, blank=True)
    address = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=100, null=True, blank=True)
    data = models.JSONField(null=True, blank=True)

    def __str__(self):
        return f"{self.site}"

    class Meta:
        verbose_name_plural = "SiteLocations"
        verbose_name = "SiteLocations"


class InchargeData(models.Model):
    id = models.AutoField(primary_key=True)
    charger_name = models.CharField(max_length=100)
    status = models.CharField(max_length=100)
    charger_id = models.CharField(max_length=100)
    conn_status = models.CharField(max_length=100)
    site = models.OneToOneField(Sites, on_delete=models.CASCADE)
    solar_status = models.CharField(max_length=100)
    usage = models.FloatField(null=True, blank=True)

    def __str__(self):
        return f"{self.charger_id}"

    class Meta:
        verbose_name_plural = "InchargeData"
        verbose_name = "InchargeData"


class Chargers(models.Model):
    """Actual eDRV charger-station attached to a Site charger"""

    charger_title = models.CharField(
        max_length=50, null=True, db_index=True
    )  # Frequently queried field
    charger_model = models.ForeignKey(
        ChargerVendor,
        on_delete=models.CASCADE,
        related_name="charger_vendor_info",
        db_index=True,
    )
    site = models.ForeignKey(
        Sites, on_delete=models.CASCADE, related_name="chargers", db_index=True
    )
    serial_number = models.CharField(
        max_length=50, null=True, db_index=True
    )  # Index for quick lookups
    station_id = models.CharField(
        max_length=50, null=True, blank=True, db_index=True
    )  # Frequently filtered
    station_name = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    api_source = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    extra_data = models.JSONField(null=True, blank=True)

    def __str__(self):
        return f"{self.charger_title}"

    class Meta:
        verbose_name_plural = "Chargers"
        verbose_name = "Chargers"
        indexes = [
            models.Index(
                fields=["site", "station_id"]
            ),  # Composite index for site + station_id filters
            models.Index(
                fields=["charger_model", "serial_number"]
            ),  # Efficient lookups by model and serial number
        ]


from django.db.models import Q


class DataTable(models.Model):
    """Holds all time-series data"""

    value_name = models.TextField()
    value = models.FloatField(null=True, blank=True)
    value_datetime = models.DateTimeField(null=True, blank=True)
    value_type = models.CharField(max_length=50)
    site = models.ForeignKey(Sites, on_delete=models.CASCADE)
    source_id = models.CharField(max_length=50)
    equipment_name = models.CharField(max_length=50, null=True)
    equipment_id = models.IntegerField(null=True)

    def __str__(self):
        return f"{self.site}"

    class Meta:
        verbose_name_plural = "DataTable"
        verbose_name = "DataTable"
        indexes = [
            models.Index(
                fields=["site", "equipment_id", "value_datetime"],
                name="site_notnull_datetime_idx",
                condition=Q(equipment_id__isnull=False),
            ),
            # Composite index for the most frequent query pattern
            models.Index(
                fields=["site", "equipment_id", "value_datetime"],
                name="site_equipment_datetime_idx",
            ),
            # Index to support filtering by site and equipment
            models.Index(fields=["site", "equipment_id"], name="site_equipment_idx"),
            # Index for datetime-based queries
            models.Index(fields=["value_datetime", "site"], name="datetime_site_idx"),
            # Index for value_name filtering and searching
            models.Index(
                fields=["site", "value_name", "value_datetime"],
                name="site_value_name_datetime_idx",
            ),
            # Index for source_id lookups
            models.Index(fields=["site", "source_id"], name="site_source_id_idx"),
            models.Index(
                fields=["site_id"], name="site_id_idx"
            ),  # tb checked since django/postgres creates auto generate index for Fkey
            # Optimized index for monthly_kWh_customer API query pattern
            models.Index(
                fields=["source_id", "value_name", "value_datetime", "site_id", "equipment_id"],
                name="monthly_kwh_query_idx",
            ),
            # Partial index for kWh queries with valid values only
            models.Index(
                fields=["source_id", "value_datetime", "site_id", "equipment_id", "value"],
                name="kwh_valid_values_idx",
                condition=Q(value_name='kWh') & Q(value__gte=0) & ~Q(value=-99),
            ),
        ]


class GeneralDetails(models.Model):
    """Model: General details model for general tab
    Shortcode: Truck
    Reason why field names are Camel case: Upon discussion, "frontend is showing exactly the
    result from Json which means, below field names are shown as it is. So it should be readable"
    ** Allowed Field types: Type_ValueName, Type_Value, value"""

    Truck_Siteid = models.OneToOneField(
        Sites, on_delete=models.CASCADE, db_column="site_id", null=True
    )

    Truck_Type = models.TextField(null=True, blank=True, db_column="truck_type")

    Truck_GenerationCapacity = models.TextField(
        null=True, blank=True, db_column="generation_capacity"
    )

    Truck_GeneratorType = models.TextField(
        null=True, blank=True, db_column="generator_type"
    )

    Truck_Level3Charger = models.TextField(
        null=True, blank=True, db_column="level3charger"
    )

    Truck_Level2Charger = models.TextField(
        null=True, blank=True, db_column="level2charger"
    )

    Truck_PropaneCapacity = models.TextField(
        null=True, blank=True, db_column="propane_capacity"
    )

    Truck_ImageUrl = models.URLField(
        max_length=200,
        null=True,
        blank=True,
        db_column="imageurl",
        default="https://s3-eboost.s3.ap-south-1.amazonaws.com/truck_name.png",
    )

    def __str__(self):
        return f"{self.Truck_Siteid}"

    class Meta:
        verbose_name_plural = "GeneralDetails"
        verbose_name = "GeneralDetails"


class LatestEquipmentValue(models.Model):
    id = models.IntegerField(primary_key=True)
    site = models.ForeignKey(Sites, db_column="site_id", on_delete=models.DO_NOTHING)
    equipment_id = models.IntegerField()
    value_name = models.TextField()
    value = models.FloatField(null=True, blank=True)
    value_datetime = models.DateTimeField(null=True, blank=True)
    value_type = models.CharField(max_length=50)
    source_id = models.CharField(max_length=50)
    equipment_name = models.CharField(max_length=50, null=True)

    class Meta:
        managed = False  # Since it's a materialized view
        db_table = "latest_equipment_values"
