from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path(
        "students/<int:student_pk>/documents/school-form/",
        views.StartSchoolFormView.as_view(),
        name="start_school_form",
    ),
    path("documents/<int:pk>/", views.DocumentDetailView.as_view(), name="detail"),
    path("documents/<int:pk>/approve/", views.ApproveView.as_view(), name="approve"),
    path("documents/<int:pk>/send-back/", views.SendBackView.as_view(), name="send_back"),
    path("documents/<int:pk>/generate/", views.GenerateView.as_view(), name="generate"),
    path("files/<int:pk>/<str:kind>/", views.DownloadView.as_view(), name="download"),
    path("approvals/", views.ApprovalQueueView.as_view(), name="approval_queue"),
]
