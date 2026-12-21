from django.contrib import admin
from django.db import transaction

from .models import DocumentType, Template, Variant
from .staleness import reopen_and_log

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

    def save_model(self, request, obj, form, change):
        """A field list says what a document prints. When it changes, what
        a translator approved is no longer what would be printed: every
        document of the variant goes back for approval, and its generated
        files are flagged, in one transaction with the save."""
        with transaction.atomic():
            before = None
            if change:
                # Held until the save: two administrators saving the same
                # variant each compare with what the other left. The model's
                # default ordering is taken off: it would join the document
                # type into the locked query.
                before = (
                    Variant.objects.select_for_update()
                    .filter(pk=obj.pk)
                    .values_list("field_list", flat=True)
                    .order_by()
                    .first()
                )
            super().save_model(request, obj, form, change)
            if not change or before == obj.field_list:
                return
            # Every document, not only the approved ones: whether there is
            # an approval to withdraw is read from each row under its lock,
            # so one given while this runs is withdrawn as well.
            for document in obj.documents.all():
                reopen_and_log(request.user, document, ["variant.field_list"])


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
