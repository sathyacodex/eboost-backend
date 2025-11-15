from django.urls import path, include
from micro_apis import views

# from django.contrib import admin
# from django.urls import path, include

urlpatterns = [
    path("incharge_collector/<str:siteid>/", views.incharge_collector),
    path(
        "update_site_location/<str:customer>/<str:siteid>/", views.update_site_location
    ),
    path(
        "site_location_history/<str:customer>/<str:siteid>/", views.site_location_history #site level site locations
    ),
    path(
        "site_location_history/", views.site_location_history #ALL site locations
    ),
    path(
        "site_location_history/<str:customer>/", views.site_location_history #customer level site_id
    ),
    path(
        "site_location_history/<str:customer>/<int:siteid>/", views.site_location_history #customer level site_id
    ),
    
   
    path("vehicle_location_history/<str:token>/", views.vehicle_location_history_download_page, name='vehicle_location_history'),
    path("customerinfo/", views.customerinfo),
    path("customersiteinfo/", views.customer_site_info),
    path("customersitedetails/", views.customer_site_details),
    path("generaldetails/<str:siteid>/", views.generaldetails),
    path(
        "admin_generaldetails/<str:customer>/<str:siteid>/", views.admin_generaldetails
    ),
    path("add_generaldetails/<str:customer>/", views.add_generaldetails),
    path("update_generaldetails/", views.update_generaldetails),
    path("permitted_customers/", views.permitted_customers),
    path("logout-cleanup/", views.cleanup_cookies),
    path("api_metainfo/<str:source_name>/", views.GlobalAPIDataView.as_view()),
    path("customer_site_locations/",views.customer_site_locations),
 
]
