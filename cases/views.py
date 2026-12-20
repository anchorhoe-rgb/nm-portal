from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, UpdateView

from audit.models import AuditLog
from audit.services import record
from documents.staleness import record_changed

from .forms import (
    ApplicationForm,
    BankAccountForm,
    BusinessForm,
    HistoryEntryForm,
    PersonForm,
    StudentCreateForm,
    StudentForm,
)
from .models import Application, BankAccount, Business, HistoryEntry, Person, Student
from .ordering import apply_default_order, place_new_person

# The parts of a case that are added, edited and deleted on the case record.
# kind in the URL -> (model, form, label shown to staff)
KINDS = {
    "person": (Person, PersonForm, "person"),
    "history": (HistoryEntry, HistoryEntryForm, "history entry"),
    "bank": (BankAccount, BankAccountForm, "bank account"),
    "business": (Business, BusinessForm, "business"),
    "application": (Application, ApplicationForm, "application"),
}
_HELD_BY_PERSON = (BankAccount, Business)


class StudentListView(LoginRequiredMixin, ListView):
    template_name = "cases/student_list.html"
    context_object_name = "students"
    paginate_by = 50

    def get_queryset(self):
        students = Student.objects.prefetch_related("people")
        q = self.request.GET.get("q", "").strip()
        intake = self.request.GET.get("intake", "").strip()
        if q:
            students = students.filter(
                Q(people__role=Person.Role.SELF, people__name_en__icontains=q)
                | Q(passport_number__icontains=q)
            ).distinct()
        if intake:
            students = students.filter(intake=intake)
        return students

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["intake"] = self.request.GET.get("intake", "").strip()
        context["intakes"] = (
            Student.objects.order_by("-intake").values_list("intake", flat=True).distinct()
        )
        return context


class StudentCreateView(LoginRequiredMixin, FormView):
    template_name = "cases/student_new.html"
    form_class = StudentCreateForm

    def form_valid(self, form):
        with transaction.atomic():
            student = Student.objects.create(intake=form.cleaned_data["intake"].strip())
            Person.objects.create(
                student=student, role=Person.Role.SELF, name_en=form.cleaned_data["name_en"]
            )
            record(self.request.user, AuditLog.Action.CREATE, target="student", student=student)
        return redirect("cases:student_detail", pk=student.pk)


class StudentDetailView(LoginRequiredMixin, DetailView):
    model = Student
    template_name = "cases/student_detail.html"
    context_object_name = "student"

    def get_queryset(self):
        # One people query serves the heading, the title and the people table.
        return Student.objects.prefetch_related("people")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.object
        context["people"] = student.people.all()
        context["history"] = student.history.all()
        context["bank_accounts"] = BankAccount.objects.filter(
            person__student=student
        ).select_related("person")
        context["businesses"] = Business.objects.filter(person__student=student).select_related(
            "person"
        )
        context["applications"] = student.applications.select_related("school")
        context["documents"] = student.documents.select_related(
            "document_type", "variant", "application__school"
        ).prefetch_related("generated_files")
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        record(request.user, AuditLog.Action.VIEW, target="student", student=self.object)
        return response


class StudentUpdateView(LoginRequiredMixin, UpdateView):
    model = Student
    form_class = StudentForm
    template_name = "cases/student_form.html"
    context_object_name = "student"

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        record(request.user, AuditLog.Action.VIEW, target="student", student=self.object)
        return response

    def form_valid(self, form):
        if not form.changed_data:
            return redirect("cases:student_detail", pk=self.object.pk)
        with transaction.atomic():
            self.object = form.save()
            record(
                self.request.user,
                AuditLog.Action.UPDATE,
                target="student",
                detail=", ".join(form.changed_data)[:200],
                student=self.object,
            )
            record_changed(
                self.request.user, self.object, {f"student.{name}" for name in form.changed_data}
            )
        return redirect("cases:student_detail", pk=self.object.pk)


class FamilyOrderResetView(LoginRequiredMixin, View):
    """Hand a family's order back to the default rule."""

    def post(self, request, pk):
        student = get_object_or_404(Student, pk=pk)
        with transaction.atomic():
            student.family_order_by_hand = False
            student.save(update_fields=["family_order_by_hand", "updated_at"])
            apply_default_order(student)
            record(
                request.user,
                AuditLog.Action.UPDATE,
                target="student",
                detail="family order reset",
                student=student,
            )
            record_changed(request.user, student, {"person.sort_order"})
        return redirect("cases:student_detail", pk=student.pk)


class ChildMixin(LoginRequiredMixin):
    """Shared by the add, edit and delete views for one part of a case."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if kwargs["kind"] not in KINDS:
            raise Http404("Unknown part of a case")
        self.kind = kwargs["kind"]
        # Not form_class: the delete view must keep Django's empty confirm form.
        self.model, self.child_form_class, self.kind_label = KINDS[self.kind]
        self.student = get_object_or_404(Student, pk=kwargs["student_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        # Only rows that belong to the student in the URL.
        if self.model in _HELD_BY_PERSON:
            return self.model.objects.filter(person__student=self.student)
        return self.model.objects.filter(student=self.student)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["student"] = self.student
        context["kind_label"] = self.kind_label
        return context

    def get_success_url(self):
        return reverse("cases:student_detail", args=[self.student.pk])

    def log(self, action, detail=""):
        record(
            self.request.user, action, target=self.kind, detail=detail[:200], student=self.student
        )

    def changed(self, *what):
        """Tell the documents which part of the record changed, for example
        changed("added") or changed("birth_date", "role")."""
        record_changed(self.request.user, self.student, {f"{self.kind}.{name}" for name in what})


class ChildFormMixin(ChildMixin):
    template_name = "cases/child_form.html"

    def get_form_class(self):
        return self.child_form_class

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["student"] = self.student
        return kwargs


class ChildCreateView(ChildFormMixin, CreateView):
    def form_valid(self, form):
        with transaction.atomic():
            self.object = form.save()
            if self.model is Person:
                place_new_person(self.student, self.object)
            self.log(AuditLog.Action.CREATE)
            self.changed("added")
        return redirect(self.get_success_url())


class ChildUpdateView(ChildFormMixin, UpdateView):
    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        self.log(AuditLog.Action.VIEW)
        return response

    def form_valid(self, form):
        if not form.changed_data:
            return redirect(self.get_success_url())
        changed = set(form.changed_data)
        with transaction.atomic():
            self.object = form.save()
            if self.model is Person:
                if "sort_order" in changed:
                    # From now on this family's order belongs to staff.
                    if not self.student.family_order_by_hand:
                        self.student.family_order_by_hand = True
                        self.student.save(update_fields=["family_order_by_hand", "updated_at"])
                elif changed & {"birth_date", "role"} and not self.student.family_order_by_hand:
                    apply_default_order(self.student)
            self.log(AuditLog.Action.UPDATE, ", ".join(form.changed_data))
            if self.model is Person and changed & {"birth_date", "role"}:
                # The default family order may have moved people.
                changed.add("sort_order")
            self.changed(*changed)
        return redirect(self.get_success_url())


class ChildDeleteView(ChildMixin, DeleteView):
    template_name = "cases/child_confirm_delete.html"

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.model is Person:
            # The student's own record is removed only with the whole case.
            queryset = queryset.exclude(role=Person.Role.SELF)
        return queryset

    def blocked_message(self):
        """Why this row cannot be deleted yet, or an empty string."""
        if self.model is Application:
            documents = self.object.documents.count()
            if not documents:
                return ""
            return (
                f"This application has {documents} document(s). "
                "An application that has documents is kept."
            )
        if self.model is not Person:
            return ""
        accounts = self.object.bank_accounts.count()
        businesses = self.object.businesses.count()
        if not accounts and not businesses:
            return ""
        return (
            f"This person holds {accounts} bank account(s) and {businesses} business(es). "
            "Delete or move those first."
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["blocked_message"] = self.blocked_message()
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        self.log(AuditLog.Action.VIEW)
        return response

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self.blocked_message():
            # Deleting would silently take what the row holds with it.
            return self.render_to_response(self.get_context_data())
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        with transaction.atomic():
            self.object.delete()
            self.log(AuditLog.Action.DELETE)
            self.changed("deleted")
        return redirect(self.get_success_url())
