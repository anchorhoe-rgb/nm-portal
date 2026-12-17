from django.urls import path

from . import views

app_name = "cases"

urlpatterns = [
    path("", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_new"),
    path("students/<int:pk>/", views.StudentListView.as_view(), name="student_detail"),
]
