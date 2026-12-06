from django.contrib.admin.apps import AdminConfig


class StoreAdminConfig(AdminConfig):
    default_site = 'myapp.admin_site.StoreAdminSite'
