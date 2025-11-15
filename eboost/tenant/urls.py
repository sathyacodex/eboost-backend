from django.urls import path
from tenant import views

urlpatterns = [
    path("userinfo/", views.userinfo),
    path("site/<str:customer>/<str:siteid>/", views.retrieve_update_del_site),
    path("site/<str:customer>/", views.list_create_site),
    path("email_list/", views.customer_email_list),
]
