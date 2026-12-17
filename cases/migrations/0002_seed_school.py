from django.db import migrations


def add_school(apps, schema_editor):
    School = apps.get_model("cases", "School")
    School.objects.get_or_create(name="Edo Cultural Center")


def remove_school(apps, schema_editor):
    School = apps.get_model("cases", "School")
    School.objects.filter(name="Edo Cultural Center", applications__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("cases", "0001_initial")]
    operations = [migrations.RunPython(add_school, remove_school)]
