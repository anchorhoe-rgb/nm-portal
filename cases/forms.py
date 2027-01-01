from django import forms

from .models import Application, BankAccount, Business, HistoryEntry, Person, Student


def _date():
    return forms.DateInput(attrs={"type": "date"})


class StudentCreateForm(forms.Form):
    name_en = forms.CharField(label="Student name (English)", max_length=200)
    intake = forms.CharField(label="Intake", max_length=20, help_text="For example 2027-04")


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "intake",
            "status",
            "passport_number",
            "passport_issue_date",
            "passport_expiry_date",
            "passport_authority",
            "place_of_birth",
            "study_purpose_ja",
            "plan_after_study",
            "exchange_rate",
            "exchange_rate_date",
        ]
        widgets = {
            "passport_issue_date": _date(),
            "passport_expiry_date": _date(),
            "exchange_rate_date": _date(),
        }


class StudentScopedForm(forms.ModelForm):
    """Base for forms that add or edit one part of a student's case."""

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        if "person" in self.fields:
            # Only people in this case can hold its accounts and businesses.
            self.fields["person"].queryset = student.people.all()

    def save(self, commit=True):
        obj = super().save(commit=False)
        if hasattr(obj, "student_id") and obj.student_id is None:
            obj.student = self.student
        if commit:
            obj.save()
        return obj


class PersonForm(StudentScopedForm):
    class Meta:
        model = Person
        fields = [
            "role",
            "name_en",
            "is_sponsor",
            "national_id",
            "birth_date",
            "gender",
            "father_name",
            "ethnicity",
            "religion",
            "occupation",
            "address",
            "phone",
            "marital_status",
            "annual_income",
            "sort_order",
        ]
        widgets = {"birth_date": _date()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # A new person is placed by the default family order, and the
        # student's own record always keeps position 0.
        if not self.instance.pk or self.instance.role == Person.Role.SELF:
            del self.fields["sort_order"]

    def clean_name_en(self):
        # Same rule as Person.save(); capitals can make a name longer.
        name = " ".join(self.cleaned_data["name_en"].upper().split())
        max_length = Person._meta.get_field("name_en").max_length
        if len(name) > max_length:
            raise forms.ValidationError(
                f"This name is too long once written in capitals (at most {max_length} characters)."
            )
        return name

    def clean_sort_order(self):
        sort_order = self.cleaned_data["sort_order"]
        if sort_order < 1:
            raise forms.ValidationError("Family members are numbered from 1.")
        return sort_order

    def clean_role(self):
        role = self.cleaned_data["role"]
        was_applicant = bool(self.instance.pk) and self.instance.role == Person.Role.SELF
        if was_applicant and role != Person.Role.SELF:
            raise forms.ValidationError("The student's own record cannot change role.")
        if role == Person.Role.SELF:
            others = self.student.people.filter(role=Person.Role.SELF)
            if self.instance.pk:
                others = others.exclude(pk=self.instance.pk)
            if others.exists():
                raise forms.ValidationError("This case already has a student record.")
        return role


class HistoryEntryForm(StudentScopedForm):
    class Meta:
        model = HistoryEntry
        fields = ["kind", "place_name", "address", "start_date", "end_date", "ongoing", "note"]
        widgets = {"start_date": _date(), "end_date": _date()}


class BankAccountForm(StudentScopedForm):
    class Meta:
        model = BankAccount
        fields = ["person", "bank", "account_number", "account_type"]


class BusinessForm(StudentScopedForm):
    class Meta:
        model = Business
        fields = ["person", "name", "address", "licence_number"]


class ApplicationForm(StudentScopedForm):
    class Meta:
        model = Application
        fields = ["school", "status"]

    def clean_school(self):
        school = self.cleaned_data["school"]
        # A school form is built for one school, and an approved one would
        # stay approved for the school the application has left.
        if (
            self.instance.pk
            and school.pk != self.instance.school_id
            and self.instance.documents.exists()
        ):
            raise forms.ValidationError(
                "An application that has documents keeps its school. "
                "Add a new application for the other school."
            )
        others = self.student.applications.filter(school=school)
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise forms.ValidationError("This student is already applying to this school.")
        return school
