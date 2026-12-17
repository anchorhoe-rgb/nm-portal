from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect
from django.views.generic import FormView, ListView

from audit.models import AuditLog
from audit.services import record

from .forms import StudentCreateForm
from .models import Person, Student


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
        context["intake"] = self.request.GET.get("intake", "")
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
