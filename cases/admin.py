from django.contrib import admin

from .models import School

# Only setup data is in the admin. Student data is edited on the case
# record screen, where every view and change is written to the audit log.
admin.site.register(School)
