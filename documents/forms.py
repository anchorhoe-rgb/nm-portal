from django import forms

from .models import Document, DocumentType, Variant

ALREADY_STARTED = "This application already has this form."


class ApplicationChoiceField(forms.ModelChoiceField):
    """An application is shown as its school. The page already says whose
    it is, and the school is read with the application, so listing the
    choices asks nothing more of the database for each one."""

    def label_from_instance(self, application):
        return application.school.name


class SchoolFormStartForm(forms.Form):
    """Pick which school form to prepare, and for which application."""

    application = ApplicationChoiceField(queryset=None)
    variant = forms.ModelChoiceField(queryset=None, label="Form")

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["application"].queryset = student.applications.select_related("school")
        self.fields["variant"].queryset = Variant.objects.filter(
            document_type__kind=DocumentType.Kind.SCHOOL_FORM
        ).select_related("document_type")

    def already_started(self, application, variant):
        return Document.objects.filter(
            application=application, document_type=variant.document_type
        ).exists()

    def clean(self):
        cleaned = super().clean()
        application, variant = cleaned.get("application"), cleaned.get("variant")
        if application is None or variant is None:
            # Both are required, and each field has said so itself.
            return cleaned
        # The lists of choices already hold only this student's applications
        # and only school forms. The rules are written out here as well, so
        # they do not rest on how the lists happen to be built.
        if application.student_id != self.student.pk:
            raise forms.ValidationError("This application belongs to another student.")
        if variant.document_type.kind != DocumentType.Kind.SCHOOL_FORM:
            raise forms.ValidationError("This is not a school form.")
        if variant.school_id != application.school_id:
            raise forms.ValidationError("This form belongs to a different school.")
        if self.already_started(application, variant):
            raise forms.ValidationError(ALREADY_STARTED)
        return cleaned
