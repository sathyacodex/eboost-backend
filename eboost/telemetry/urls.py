# urls.py
from django.urls import path
from . import views

app_name = "iot_monitoring"

urlpatterns = [

    path('customer/<str:customer_name>/sites/<str:site_id>/generators/<str:generator_name>/topics/', views.store_topic, name='store_topic'),
    path('customer/<str:customer_name>/sites/<str:site_id>/generators/<str:generator_name>/payloads/',
         views.store_payload, name='store_payload'),

    path(
        'customer/<str:customer_name>/sites/payloads/list/',
        views.get_site_payloads,
        name='get_site_payloads'
    ),
    path('all_customer_list/', views.get_all_customers_payloads, name='get_all_customers_payloads'),
    path('list_latest_payloads/', views.list_latest_payloads, name='list_all_latest_payloads'),
    path('modalConfig/', views.modal_config, name='modal_config'),
]
