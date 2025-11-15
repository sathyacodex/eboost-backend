from django.contrib import admin

admin.site.site_header = "Eboost Tenant"
admin.site.site_title = "Eboost Tenant panel"
admin.site.index_title = "Welcome Eboost Tenant"
from django_tenants.admin import TenantAdminMixin

from tenant.models import Tenant


from .models import Sites, InchargeData

admin.site.register(Sites)

admin.site.register(InchargeData)


@admin.register(Tenant)
class ClientAdmin(TenantAdminMixin, admin.ModelAdmin):
    list_display = ("name", "email")
