from django.db import models
from django.contrib.auth.models import AbstractUser
from django_tenants.models import TenantMixin, DomainMixin


class Tenant(TenantMixin):
    name = models.CharField(max_length=100)
    created_on = models.DateField(auto_now_add=True)
    email = models.EmailField(max_length=254, null=False, blank=False)
    address = models.TextField()
    phone = models.TextField()
    customer_logo = models.URLField(null=True, blank=True)
    preferences = models.JSONField(null=True, blank=True)
    # default true, schema will be automatically created and synced when it is saved
    auto_create_schema = True
    auto_drop_schema = True

    class Meta:
        verbose_name_plural = "Tenant"
        # db_table = 'customer'


class Domain(DomainMixin):
    pass


class LocalUserAccounts(AbstractUser):
    """Django custom user model"""

    schema = models.CharField(max_length=100, null=True, blank=True)
    email = models.EmailField(max_length=254, unique=True)
    show_intro = models.BooleanField(null=True, blank=True, default=True)

    def __str__(self):
        return f"{self.email}"

    class Meta:
        verbose_name_plural = "LocalUserAccounts"
        verbose_name = "LocalUserAccounts"
