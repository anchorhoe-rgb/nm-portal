from django.db import models
from django.db.models import F, Q


class Student(models.Model):
    """One student's case. Facts about people live on Person."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUBMITTED = "submitted", "Submitted"
        CLOSED = "closed", "Closed"

    intake = models.CharField(max_length=20, help_text="For example 2027-04")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    passport_number = models.CharField(max_length=30, blank=True)
    passport_issue_date = models.DateField(null=True, blank=True)
    passport_expiry_date = models.DateField(null=True, blank=True)
    passport_authority = models.CharField(max_length=100, blank=True)
    place_of_birth = models.CharField(max_length=100, blank=True)
    study_purpose_ja = models.TextField("Reason for study (Japanese)", blank=True)
    plan_after_study = models.TextField(blank=True)
    exchange_rate = models.DecimalField(
        "Exchange rate (yen per kyat)", max_digits=12, decimal_places=6, null=True, blank=True
    )
    exchange_rate_date = models.DateField(null=True, blank=True)
    family_order_by_hand = models.BooleanField(
        default=False,
        help_text="Set once staff change a family position. The order is then left alone.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def applicant(self):
        # Loops over people.all() so a prefetch on the list page is reused.
        return next((p for p in self.people.all() if p.role == Person.Role.SELF), None)

    @property
    def sponsor(self):
        return next((p for p in self.people.all() if p.is_sponsor), None)

    def __str__(self):
        applicant = self.applicant
        name = applicant.name_en if applicant else "Unnamed student"
        return f"{name} ({self.intake})"


class Person(models.Model):
    """Everyone in a case, including the student. The sponsor is a person
    with is_sponsor set, never a separate record."""

    class Role(models.TextChoices):
        SELF = "self", "Student"
        FATHER = "father", "Father"
        MOTHER = "mother", "Mother"
        SIBLING = "sibling", "Sibling"
        OTHER = "other", "Other"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    class MaritalStatus(models.TextChoices):
        SINGLE = "single", "Single"
        MARRIED = "married", "Married"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="people")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_sponsor = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(
        default=0, help_text="Position in family lists. Set automatically; change to reorder."
    )
    name_en = models.CharField("Name (English)", max_length=200)
    national_id = models.CharField("National ID number", max_length=50, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    father_name = models.CharField("Father's name", max_length=200, blank=True)
    ethnicity = models.CharField(max_length=50, blank=True)
    religion = models.CharField(max_length=50, blank=True)
    occupation = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    marital_status = models.CharField(max_length=10, choices=MaritalStatus.choices, blank=True)
    annual_income = models.DecimalField(
        "Annual income (kyat)", max_digits=16, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["student"], condition=Q(role="self"), name="one_applicant_per_student"
            )
        ]
        verbose_name_plural = "people"

    def save(self, *args, **kwargs):
        self.name_en = " ".join(self.name_en.upper().split())
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name_en} ({self.get_role_display()})"


class HistoryEntry(models.Model):
    """Schooling, Japanese study, employment and past visits to Japan."""

    class Kind(models.TextChoices):
        EDUCATION = "education", "Education"
        JAPANESE_STUDY = "japanese_study", "Japanese study"
        EMPLOYMENT = "employment", "Employment"
        JAPAN_ENTRY = "japan_entry", "Visit to Japan"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="history")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    place_name = models.CharField("School, company or purpose", max_length=200)
    address = models.CharField(max_length=300, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    ongoing = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = [F("start_date").asc(nulls_last=True), "id"]
        verbose_name_plural = "history entries"

    def __str__(self):
        return f"{self.get_kind_display()}: {self.place_name}"


class BankAccount(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="bank_accounts")
    bank = models.CharField(max_length=100)
    account_number = models.CharField(max_length=50)
    account_type = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.bank} account"


class Business(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="businesses")
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    licence_number = models.CharField(max_length=50, blank=True)

    class Meta:
        verbose_name_plural = "businesses"

    def __str__(self):
        return self.name


class School(models.Model):
    name = models.CharField(max_length=200, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Application(models.Model):
    """A student applying to one school."""

    class Status(models.TextChoices):
        PREPARING = "preparing", "Preparing"
        SUBMITTED = "submitted", "Submitted"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="applications")
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREPARING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["student", "school"], name="one_application_per_school")
        ]

    def __str__(self):
        return f"{self.student} to {self.school}"
