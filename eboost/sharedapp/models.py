from django.db import models
from tenant.models import Tenant  # Assuming you already have this
from django.core.validators import MinValueValidator, MaxValueValidator
from django.contrib.postgres.fields import ArrayField
from django.db.models import JSONField
class ChargerVendor(models.Model):
    """a.k.a Charger model"""

    id = models.AutoField(primary_key=True)
    vendor = models.TextField()
    model = models.CharField(max_length=50, unique=True)
    capacity = models.FloatField(null=True, blank=True)
    charger_type = models.TextField()
    connectors = models.IntegerField(null=True, blank=True)
    image_src = models.URLField(max_length=200, null=True, blank=True)
    charger_link = models.URLField(max_length=200, null=True, blank=True)

    def __str__(self):
        return f"{self.vendor}"

    class Meta:
        verbose_name_plural = "ChargerVendor"
        verbose_name = "ChargerVendor"


class APIMetaData(models.Model):
    """Stores metadata info of/from a source - acts as a lookup table"""

    id = models.AutoField(primary_key=True)
    source_name = models.CharField(max_length=50, unique=True)
    data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.source_name}"

    class Meta:
        verbose_name_plural = "APIMetaData"
        verbose_name = "APIMetaData"

from django.db import models
# carbone templates
class ReportTemplate(models.Model):
    REPORT_TYPE_CHOICES = [
        ("EngineHours", "Engine Hours"),
        ("DailySystemStatus", "Daily System Status"),
        ("DailyAlarmStatus", "Daily Alarm Status"),
        ("FuelLevel", "Fuel Level"),
		("EnergyUsageReport", "Energy Usage "),
         ("WeeklyEnergyUsage", "Weekly Energy Usage "),
         ("DailyVehicleLocation","Daily Vehicle Location"),
         ("FuelConsumptionReport","Fuel Consumption Report")
        
         
        # Add more types as needed
    ]

    FILE_TYPE_CHOICES = [
        ("pdf", "PDF"),
        ("html", "HTML"),
        ("xlsx", "Excel"),
    ]

    report_type = models.CharField(max_length=50, choices=REPORT_TYPE_CHOICES)
    templateFileType = models.CharField(max_length=10, choices=FILE_TYPE_CHOICES)

    is_global = models.BooleanField(default=False)  # ✅ NEW FIELD

    tenant_id = models.CharField(
        max_length=100, null=True, blank=True,
        help_text="Only set if the template is tenant-specific."
    )
   
    file = models.FileField(upload_to='carbone/templates/', null=True, blank=True)
    carbone_id = models.CharField(max_length=255, null=True, blank=True)
    column_headers = JSONField(null=True, blank=True, help_text="Array of header mappings like [{'headerText': 'Date', 'headerValue': 'date'}]")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        # Custom validation to enforce global or tenant-specific (but not both)
        from django.core.exceptions import ValidationError
        if self.is_global and self.tenant_id:
            raise ValidationError("A template cannot be both global and tenant-specific.")
        if not self.is_global and not self.tenant_id:
            raise ValidationError("Provide either a tenant_id or mark the template as global.")

    def __str__(self):
        return f"{self.report_type} ({self.templateFileType})"

    class Meta:
        verbose_name = "Report Template"
        verbose_name_plural = "Report Templates"
        ordering = ["-created_at"]


class ReportSchedule(models.Model):
    REPORT_TYPES = [
       ("EngineHours", "Engine Hours"),
        ("DailySystemStatus", "Daily System Status"),
        ("DailyAlarmStatus", "Daily Alarm Status"),
        ("FuelLevel", "Fuel Level"),
		("EnergyUsageReport", "Energy Usage Report"),
         ("WeeklyEnergyUsage", "Weekly Energy Usage "),
        ("DailyVehicleLocation","Daily Vehicle Location"),
        ("FuelConsumptionReport","Fuel Consumption Report")

		
        
    ]

    RECURRENCE_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('yearly', 'Yearly'),
    ]

    FILE_TYPES = [
        ('pdf', 'PDF'),
        ('html', 'HTML'),
        ('xlsx', 'Excel'),
        ('htmlInline', 'HTML Inline'),
    ]

    tenant_names = ArrayField(
        base_field=models.CharField(max_length=100),
        help_text="List of tenant names"
    )
    report_name = models.CharField(
            max_length=255,
            null=True,
            blank=True,
            help_text="Custom report schedule name"  # ✅ NEW FIELD
        )
    report_type = models.CharField(max_length=50, choices=REPORT_TYPES)
    column_headers = JSONField(
        null=True,
        blank=True,
        help_text='List of column headers as objects with headerText and headerValue'
    )
    # recurrence = models.CharField(max_length=10, choices=RECURRENCE_CHOICES)
    recurrence = models.CharField(
    max_length=10,
    choices=RECURRENCE_CHOICES,
    null=True,
    blank=True,
    help_text="Recurrence pattern (daily/weekly/monthly/yearly). Optional for single reports."
)

    
    hour = models.CharField(
        max_length=10,
        null=True,
        blank=True,
        help_text='Hour for cron schedule. Example: "0", "12", "*"'
    )

    email_to = ArrayField(
        base_field=models.EmailField(),
        null=True,
        blank=True,
        help_text="List of recipient email addresses"
    )

    file_types = ArrayField(
        base_field=models.CharField(max_length=10, choices=FILE_TYPES),
        default=list
    )
   
    filter_customer_type = models.CharField(
            max_length=100,
            null=True,
            blank=True,
            help_text="Optional filter type to differentiate report data logic"
        )
    created_by_customer = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Who created this report schedule"
    )
    is_periodic = models.BooleanField(
    default=True,
    help_text="Whether this report is periodic (repeating) or a one-time single report"
)
    # created_by = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False, help_text="Whether this report schedule is archived")
    # timezone = models.CharField(max_length=50, default='UTC')
    timezone = models.CharField(max_length=50, default='America/Chicago')


    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{', '.join(self.tenant_names)} - {self.report_type} ({self.recurrence})"

    class Meta:
        verbose_name = "Report Schedule"
        verbose_name_plural = "Report Schedules"

class ReportLog(models.Model):
    report_schedule = models.ForeignKey(
        'ReportSchedule',
        on_delete=models.CASCADE,
        related_name='logs',
        help_text="Reference to the associated report schedule"
    )
    description = models.TextField(
        null=True,
        blank=True,
        help_text="Optional description of the report execution"
    )
    email_sent = models.BooleanField(
        default=False,
        help_text="Indicates if an email was sent during the report execution"
    )
    formats = models.JSONField(default=list)  # Stores formats like ["pdf", "html", "xlsx"]
    report_paths = models.JSONField(default=dict)  # Stores paths like {"pdf": "/path/to/file.pdf"}

    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Timestamp when the log entry was created"
    )

    def __str__(self):
        return f"Log for {self.report_schedule.report_name} at {self.created_at}"