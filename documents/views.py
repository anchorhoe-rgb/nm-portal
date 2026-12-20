from pathlib import PurePath

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from audit.models import AuditLog
from audit.services import record
from cases.models import Student

from . import checks, display, workflow
from .fieldlist import validate_field_list
from .forms import ALREADY_STARTED, SchoolFormStartForm
from .generation import BAD_FIELD_LIST, GenerationError, generate
from .models import Document, GeneratedFile

# Fixed text for staff. None carries a value from the record.
NOT_A_TRANSLATOR = "Only a translator can approve a document."
CHANGED_SINCE_OPENED = "This document changed since you opened it. Review it again."


def log(request, action, document, target="document", detail=""):
    """One audit row about a document. `detail` names fields, never values."""
    record(
        request.user, action, target=target, detail=detail[:200],
        student=document.student, document=document,
    )


def for_review():
    """Documents with everything the review screen reads, so the screen
    asks the same number of questions of a small case and a large one."""
    return Document.objects.select_related(
        "student", "document_type", "variant__document_type", "application__school", "approved_by"
    ).prefetch_related(
        "student__people",
        "student__history",
        Prefetch("generated_files", queryset=GeneratedFile.objects.select_related("template")),
    )


def examine(document):
    """Return (results, readable): the check results, and whether the
    document's values can be built at all. When they cannot, the one
    result says why, and nothing may try to build or show them."""
    variant = document.variant
    if validate_field_list(variant.field_list, variant.document_type.core_fields):
        return [checks.Result(checks.BLOCKING, "field_list", BAD_FIELD_LIST)], False
    results = checks.run(document)
    return results, [result.code for result in results] != ["stored_values"]


class StartView(LoginRequiredMixin, FormView):
    """Shared by the two ways to start a document."""

    template_name = "documents/start.html"
    heading = ""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.student = get_object_or_404(Student, pk=kwargs["student_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["student"] = self.student
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["student"] = self.student
        context["heading"] = self.heading
        return context


class StartSchoolFormView(StartView):
    form_class = SchoolFormStartForm
    heading = "Start a school form"

    def form_valid(self, form):
        variant = form.cleaned_data["variant"]
        application = form.cleaned_data["application"]
        try:
            with transaction.atomic():
                # A school form has nothing to upload, so it starts as entered.
                document = Document.objects.create(
                    student=self.student,
                    document_type=variant.document_type,
                    variant=variant,
                    application=application,
                    status=Document.Status.ENTERED,
                )
                log(self.request, AuditLog.Action.CREATE, document)
        except IntegrityError:
            # Someone else started the same form after this form was checked.
            if not form.already_started(application, variant):
                raise
            form.add_error(None, ALREADY_STARTED)
            return self.form_invalid(form)
        return redirect("documents:detail", pk=document.pk)


class DocumentDetailView(LoginRequiredMixin, DetailView):
    """Review: the values, the check results, the files and what can be done next."""

    template_name = "documents/document_detail.html"
    context_object_name = "document"

    def get_queryset(self):
        return for_review()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        document = self.object
        user = self.request.user
        results, readable = examine(document)
        context["student"] = document.student
        context["results"] = results
        context["readable"] = readable
        context["blocked"] = bool(checks.blocking(results))
        if readable:
            # Building from values that do not fit would fail, not show them.
            context["fields"], context["tables"] = display.describe(document)
            context["seen"] = display.fingerprint(document)
        newest = document.variant.templates.first()
        files = list(document.generated_files.all())
        for file in files:
            # Generating again would use the variant's newest template.
            file.from_older_template = (
                not file.out_of_date and newest is not None and file.template_id != newest.pk
            )
        context["files"] = files
        entered = document.status == Document.Status.ENTERED
        approved = document.status == Document.Status.APPROVED
        context["can_approve"] = user.is_translator and entered and readable
        context["can_send_back"] = user.is_translator and approved
        context["can_generate"] = approved
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        log(request, AuditLog.Action.VIEW, self.object)
        return response


class DocumentActionView(LoginRequiredMixin, View):
    """A button on the review screen. Subclasses say what it does.

    The step and its audit row are kept or undone together. The answer is
    always a redirect to the review screen, which reads the document anew:
    nothing is shown from the copy this view worked on."""

    def post(self, request, pk):
        document = get_object_or_404(Document.objects.select_related("student"), pk=pk)
        try:
            with transaction.atomic():
                self.act(request, document)
        except Document.DoesNotExist:
            # Deleted between the page and the button.
            raise Http404("No such document") from None
        except workflow.WorkflowError as error:
            messages.error(request, str(error))
        return redirect("documents:detail", pk=document.pk)


class ApproveView(DocumentActionView):
    def act(self, request, document):
        if not request.user.is_translator:
            raise workflow.WorkflowError(NOT_A_TRANSLATOR)
        # From here to the end of the transaction nobody else can approve
        # or reopen this document, and a change on the case record that
        # this document prints waits at the same lock.
        workflow.lock(document)
        fresh = for_review().get(pk=document.pk)
        if fresh.status != Document.Status.ENTERED:
            # Said first: to someone pressing Approve on a document that is
            # already approved, "it changed" would not be the reason.
            raise workflow.WorkflowError(workflow.NOT_ENTERED)
        results, readable = examine(fresh)
        if not readable:
            raise workflow.WorkflowError(results[0].message)
        # The translator approves what the screen showed them, so the
        # document must still be what it was when the screen was made.
        if request.POST.get("seen", "") != display.fingerprint(fresh):
            raise workflow.WorkflowError(CHANGED_SINCE_OPENED)
        workflow.approve(document, request.user)
        log(request, AuditLog.Action.APPROVE, document)
        messages.success(request, "Approved.")


class SendBackView(DocumentActionView):
    def act(self, request, document):
        workflow.send_back(document, request.user)
        log(request, AuditLog.Action.UPDATE, document, detail="sent back")
        messages.success(request, "Sent back to entered.")


class GenerateView(LoginRequiredMixin, View):
    """Make the files. Filling and converting take time and write to
    storage, so this runs in no transaction of its own: `generate` opens
    one only to record the file, and the audit row is written inside it."""

    def post(self, request, pk):
        document = get_object_or_404(
            Document.objects.select_related(
                "student", "document_type", "variant__document_type", "approved_by"
            ),
            pk=pk,
        )
        try:
            generated = generate(
                document,
                request.user,
                on_saved=lambda saved: log(
                    request, AuditLog.Action.CREATE, document, target="generated_file"
                ),
            )
        except Document.DoesNotExist:
            # Deleted while the file was being made. `generate` kept nothing.
            raise Http404("No such document") from None
        except GenerationError as error:
            for message in error.messages:
                messages.error(request, message)
        else:
            messages.success(request, "The file was generated.")
            if generated.pdf_note:
                messages.warning(request, generated.pdf_note)
        return redirect("documents:detail", pk=document.pk)


class DownloadView(LoginRequiredMixin, View):
    """Generated files are never served by URL: they come through here,
    to signed-in users only, and each download is logged."""

    # kind in the URL -> (the file's field, the endings it may have)
    KINDS = {"office": ("office_file", (".docx", ".xlsx")), "pdf": ("pdf_file", (".pdf",))}

    def get(self, request, pk, kind):
        if kind not in self.KINDS:
            raise Http404("No such file")
        generated = get_object_or_404(
            GeneratedFile.objects.select_related("document__student", "document__document_type"), pk=pk
        )
        field, suffixes = self.KINDS[kind]
        stored = getattr(generated, field)
        if generated.out_of_date or not stored:
            raise Http404("No such file")
        suffix = PurePath(stored.name).suffix.lower()
        if suffix not in suffixes:
            raise Http404("No such file")
        # Opened before the download is logged: a file that is not in
        # storage is not found, and no row says it was handed out.
        try:
            opened = stored.open("rb")
        except FileNotFoundError:
            # The error names the place on disk, so it is not passed on.
            raise Http404("No such file") from None
        document = generated.document
        try:
            log(request, AuditLog.Action.VIEW, document, target="generated_file", detail=kind)
        except BaseException:
            opened.close()
            raise
        # The stored name can carry a random token, so the name staff get
        # is built here. Neither holds a person's name.
        response = FileResponse(
            opened,
            as_attachment=True,
            filename=f"{document.document_type.code}-{document.pk}{suffix}",
        )
        response["X-Content-Type-Options"] = "nosniff"
        # A generated file holds a person's details: no browser or proxy keeps it.
        response["Cache-Control"] = "private, no-store"
        return response


class ApprovalQueueView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """Every entered document, waiting for a translator."""

    template_name = "documents/approval_queue.html"
    context_object_name = "documents"

    def test_func(self):
        return self.request.user.is_translator

    def get_queryset(self):
        return (
            Document.objects.filter(status=Document.Status.ENTERED)
            .select_related("student", "document_type", "variant", "application__school")
            .prefetch_related("student__people")
            .order_by("updated_at", "id")
        )
