from django import forms
from django.contrib import admin

from .models import User


class UserAdminForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("email", "role", "printed_name", "printed_name_kana", "is_administrator", "is_active")

    def clean_email(self):
        # Same shape as User.save() stores, so the uniqueness check that
        # follows sees a duplicate that differs only by case or spaces.
        return self.cleaned_data["email"].strip().lower()


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserAdminForm
    list_display = ("email", "role", "is_administrator", "is_active", "last_login")
    list_filter = ("role", "is_administrator", "is_active")
    search_fields = ("email",)
    fields = ("email", "role", "printed_name", "printed_name_kana", "is_administrator", "is_active")

    def save_model(self, request, obj, form, change):
        if not change:
            # The portal stores no passwords; people sign in with Google.
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)
