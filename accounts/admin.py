from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "role", "is_administrator", "is_active", "last_login")
    list_filter = ("role", "is_administrator", "is_active")
    search_fields = ("email",)
    fields = ("email", "role", "is_administrator", "is_active")

    def save_model(self, request, obj, form, change):
        if not change:
            # The portal stores no passwords; people sign in with Google.
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)
