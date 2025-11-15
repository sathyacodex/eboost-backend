from django.db import models
from django.utils import timezone

import pytz

TIMEZONES = tuple(zip(pytz.all_timezones, pytz.all_timezones))

from django.contrib.postgres.indexes import GinIndex


class TelemetryTopics(models.Model):
    id = models.AutoField(primary_key=True)
    customer_name = models.CharField(max_length=50, db_index=True)
    site_id = models.CharField(
        max_length=10, db_index=True, default=None, null=True, blank=True
    )
    generator_name = models.CharField(
        max_length=50, db_index=True, default=None, null=True, blank=True
    )
    topic = models.CharField(max_length=255, db_index=True)
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "telemetry_topics"
        unique_together = ("customer_name", "site_id", "topic", "generator_name")
        ordering = ["-timestamp"]

        indexes = [
            # Customer + site + generator lookup
            models.Index(
                fields=["customer_name", "site_id", "generator_name"],
                name="idx_topics_cust_site_gen",
            ),
            # Time-based queries
            models.Index(fields=["-timestamp"], name="idx_topics_time"),
            # Topic pattern search
            models.Index(
                fields=["topic"],
                name="idx_topics_topic",
                opclasses=["varchar_pattern_ops"],
            ),
        ]


class TelemetryPayloads(models.Model):
    id = models.AutoField(primary_key=True)
    customer_name = models.CharField(max_length=50, db_index=True)
    site_id = models.CharField(max_length=10, db_index=True)
    generator_name = models.CharField(
        max_length=50, db_index=True, default=None, null=True, blank=True
    )
    topic = models.CharField(max_length=255, db_index=True)
    payload = models.JSONField()
    payload_key = models.CharField(max_length=256, db_index=True, default=None)
    payload_value = models.CharField(
        max_length=256, db_index=True, default=None, null=True, blank=True
    )
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "telemetry_payloads"
        ordering = ["-timestamp"]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "customer_name",
                    "site_id",
                    "generator_name",
                    "topic",
                    "payload_key",
                ],
                name="unique_telemetry_key",
            )
        ]

        indexes = [
            # Main lookup index
            models.Index(
                fields=["customer_name", "site_id", "generator_name", "-timestamp"],
                name="idx_payloads_latest",
            ),
            # Key-based lookup
            models.Index(
                fields=["customer_name", "site_id", "payload_key", "-timestamp"],
                name="idx_payloads_key",
            ),
            # GIN index for JSON searches (keep if you query inside payload)
            GinIndex(
                fields=["payload"],
                name="idx_payloads_json",
                opclasses=["jsonb_path_ops"],
            ),
        ]
