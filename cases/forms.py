from django import forms


class StudentCreateForm(forms.Form):
    name_en = forms.CharField(label="Student name (English)", max_length=200)
    intake = forms.CharField(label="Intake", max_length=20, help_text="For example 2027-04")
