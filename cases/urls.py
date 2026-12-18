from django.urls import path

from . import views

app_name = "cases"

urlpatterns = [
    path("", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_new"),
    path("students/<int:pk>/", views.StudentDetailView.as_view(), name="student_detail"),
    path("students/<int:pk>/edit/", views.StudentUpdateView.as_view(), name="student_edit"),
    path(
        "students/<int:pk>/family-order/reset/",
        views.FamilyOrderResetView.as_view(),
        name="family_order_reset",
    ),
    path(
        "students/<int:student_pk>/<str:kind>/new/",
        views.ChildCreateView.as_view(),
        name="child_add",
    ),
    path(
        "students/<int:student_pk>/<str:kind>/<int:pk>/edit/",
        views.ChildUpdateView.as_view(),
        name="child_edit",
    ),
    path(
        "students/<int:student_pk>/<str:kind>/<int:pk>/delete/",
        views.ChildDeleteView.as_view(),
        name="child_delete",
    ),
]
