from django.db import models
from client.models import Chargers


class Session(models.Model):
    """To dump global session data across all APIs"""

    charger = models.ForeignKey(
        Chargers, on_delete=models.CASCADE, related_name="sessions", db_index=True
    )
    session_id = models.CharField(max_length=50, null=True, blank=True)
    connector = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=20, null=True, blank=True)
    event_time = models.DateTimeField(null=True, blank=True, default=None, db_index=True)
    cost = models.JSONField(null=True, blank=True)
    metrics = models.JSONField(null=True, blank=True)
    energy_report = models.JSONField(null=True, blank=True)
    charging_activity = models.JSONField(null=True, blank=True)

    def __str__(self):
        return f"{self.session_id}"

    class Meta:
        verbose_name_plural = "Session"
        verbose_name = "Session"


class   Connector(models.Model):
    """All fields for adding chargestation data"""

    charger = models.ForeignKey(Chargers, on_delete=models.CASCADE, db_index=True)
    name = models.CharField(max_length=20, null=True, blank=True)
    location = models.JSONField(null=True, blank=True)
    connectors = models.JSONField(null=True, blank=True)
    endpoint = models.CharField(max_length=50, null=True, blank=True)
    event_time = models.DateTimeField(null=True, blank=True, db_index=True)

    def __str__(self):
        return f"{self.name}"

    class Meta:
        verbose_name_plural = "Connector"
        verbose_name = "Connector"
