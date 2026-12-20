from django.contrib import admin

from .models import DocumentType, Template, Variant

# Only setup data is in the admin, and only administrators can open it.
# Documents themselves are worked on in the portal's own screens, where
# every view and change is written to the audit log.


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "kind")


@admin.register(Variant)
class VariantAdmin(admin.ModelAdmin):
    list_display = ("document_type", "name", "school")
    list_filter = ("document_type",)


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("variant", "version", "uploaded_at", "uploaded_by")
    list_filter = ("variant",)
    fields = ("variant", "file")

    def has_change_permission(self, request, obj=None):
        # A template is never edited: upload a new version instead.
        return False

    def has_delete_permission(self, request, obj=None):
        # Old versions are kept: a mistaken upload is put right by a new one,
        # so a version number is never used twice.
        return False

    def save_model(self, request, obj, form, change):
        obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)
