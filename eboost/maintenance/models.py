from django.db import models
from django.contrib.postgres.fields import ArrayField
from sharedapp.models import ChargerVendor
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

from client.models import Sites

import pytz

TIMEZONES = tuple(zip(pytz.all_timezones, pytz.all_timezones))


class Register(models.Model):
    """Resgiter a maintenance"""

    MAINT_TYPES = {"Repetitive": "Repetitive", "Manual": "Manual"}
    register_id = models.AutoField(primary_key=True)
    site = models.ForeignKey(Sites, on_delete=models.CASCADE)
    equipment_id = models.IntegerField()
    maintenance_type = models.CharField(
        max_length=20, choices=MAINT_TYPES, default="Repetitive"
    )
    service_type = models.CharField(max_length=50)
    active = models.BooleanField(default=True)
    frequency = models.JSONField(null=True, blank=True)
    alert_threshold = models.IntegerField()
    initial_value = models.IntegerField()  # starting EH
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    data = models.JSONField(null=True, blank=True)

    def __str__(self):
        return f"{self.register_id}"

    class Meta:
        verbose_name_plural = "Register"
        verbose_name = "Register"
        constraints = [
        models.UniqueConstraint(fields=['site', 'equipment_id'], name='unique_site_equipment')
    ]


class Tickets(models.Model):
    """The ticket table where Freshdesk saves payload"""

    ticket_id = models.PositiveIntegerField()
    ticket_type = models.CharField(max_length=50)
    status = models.CharField(max_length=100)
    site = models.ForeignKey(Sites, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    maint_register = models.ForeignKey(Register, on_delete=models.SET_NULL, null=True, blank=True)
    data = models.JSONField(null=True, blank=True, default=None)

    def __str__(self):
        return f"{self.ticket_id}"

    class Meta:
        verbose_name_plural = "Tickets"
        verbose_name = "Tickets"
