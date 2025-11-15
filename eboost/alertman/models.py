from django.db import models
from client.models import Sites


class Alerts(models.Model):
    """Model for Alert ecords"""

    alertid = models.AutoField(primary_key=True)
    alert_name = models.CharField(max_length=50, unique=True)
    query_string = models.JSONField(null=True)
    flag = models.IntegerField(default=0)
    site_name = models.CharField(max_length=50)
    site = models.ForeignKey(
        Sites, on_delete=models.CASCADE, related_name="alert_relatedsite"
    )
    communication = models.JSONField(null=True)
    source_id = models.CharField(max_length=50)
    equipment_name = models.CharField(max_length=50, null=True)
    equipment_id = models.IntegerField(null=True)

    def __str__(self):
        return f"{self.alertid}"

    class Meta:
        """Meta info about the Records model. We explicitly order by name of alert in asc"""

        unique_together = ["query_string", "site", "equipment_id"]
        verbose_name_plural = "Alerts"
        verbose_name = "Alerts"
        ordering = ["alert_name"]


class Records(models.Model):
    """Keeps records of all alarms generated for sites"""

    record_id = models.AutoField(primary_key=True)
    # alert: alert_id
    alert = models.ForeignKey(Alerts, on_delete=models.CASCADE)
    alert_name = models.CharField(max_length=50)
    site_name = models.CharField(max_length=50)
    site = models.ForeignKey(
        Sites, on_delete=models.CASCADE, related_name="alertrecord_relatedsite"
    )
    timestamp = models.DateTimeField(null=True)
    recipients = models.JSONField(null=True)
    valuename = models.CharField(max_length=50)
    value = models.FloatField(null=True, blank=True)
    equipment_name = models.CharField(max_length=50, null=True)
    equipment_id = models.IntegerField(null=True)

    def __str__(self):
        return f"{self.record_id}"

    class Meta:
        """Meta class for records table with verbose names, ordering."""

        verbose_name_plural = "Records"
        verbose_name = "Records"
        ordering = ["record_id"]
