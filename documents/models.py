from pathlib import PurePath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Max

from .fieldlist import validate_field_list
from .filling.validate import validate_template


class DocumentType(models.Model):
    """What a school asks for: a school form, a translation or an original."""

    class Kind(models.TextChoices):
        SCHOOL_FORM = "school_form", "School form"
        TRANSLATION = "translation", "Translation"
        ORIGINAL_ONLY = "original_only", "Original only"

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    core_fields = models.JSONField(
        default=list, blank=True, help_text="Field names every variant must include."
    )

    class Meta:
        ordering = ["name"]

    def clean(self):
        names = self.core_fields
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise ValidationError({"core_fields": "The core fields must be a list of field names."})

    def __str__(self):
        return self.name


class Variant(models.Model):
    """One format of a document type: a school's form, a bank's layout."""

    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="variants")
    name = models.CharField(max_length=100)
    school = models.ForeignKey(
        "cases.School", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Set for a school form, empty for everything else.",
    )
    field_list = models.JSONField(default=list)

    class Meta:
        ordering = ["document_type__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["document_type", "name"], name="one_variant_per_name")
        ]

    def clean(self):
        if self.document_type_id is None:
            return
        errors = validate_field_list(self.field_list, self.document_type.core_fields)
        if errors:
            raise ValidationError({"field_list": errors})
        is_school_form = self.document_type.kind == DocumentType.Kind.SCHOOL_FORM
        if is_school_form != (self.school_id is not None):
            raise ValidationError({"school": "A school form needs a school; other documents take none."})

    def __str__(self):
        return f"{self.document_type.name} ({self.name})"


def template_path(instance, filename):
    """Where a template is stored. Only the kind of file is taken from the
    name it was uploaded with: such a name can hold a person's name, and
    can be too long for a folder to hold."""
    suffix = PurePath(filename).suffix.lower()
    if suffix not in (".docx", ".xlsx"):
        suffix = ""
    return f"templates/{instance.variant_id}/template{suffix}"


class Template(models.Model):
    """A Word or Excel file with placeholders. Old versions are kept."""

    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="templates")
    version = models.PositiveIntegerField(editable=False)
    file = models.FileField(upload_to=template_path, max_length=300)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["variant", "version"], name="one_template_per_version")
        ]

    def clean(self):
        if not self.file or self.variant_id is None:
            return
        if self.file.size > settings.MAX_UPLOAD_BYTES:
            limit = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
            raise ValidationError({"file": f"The file is too large. The limit is {limit} MB."})
        # A field list saved without being checked would break the check below.
        variant = self.variant
        if validate_field_list(variant.field_list, variant.document_type.core_fields):
            raise ValidationError({"variant": "This variant's field list is not valid. Correct it first."})
        report = validate_template(self.file.file, self.file.name, variant.field_list)
        self.file.file.seek(0)
        if not report.ok:
            raise ValidationError({"file": report.errors})
        if not report.placeholders:
            # A finished document uploaded by mistake would otherwise be
            # handed out, unchanged, as every applicant's generated file.
            raise ValidationError({"file": "This file has no placeholders: it is not a prepared template."})

    def save(self, *args, **kwargs):
        if self.version is None:
            newest = self.variant.templates.aggregate(newest=Max("version"))["newest"]
            self.version = (newest or 0) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.variant} v{self.version}"
