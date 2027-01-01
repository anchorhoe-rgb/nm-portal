from django.db import migrations

from documents.catalogue import PERSONAL_RECORD


def add(apps, schema_editor):
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant = apps.get_model("documents", "Variant")
    School = apps.get_model("cases", "School")
    document_type, _ = DocumentType.objects.get_or_create(
        code=PERSONAL_RECORD["code"],
        defaults={
            "name": PERSONAL_RECORD["name"],
            "kind": PERSONAL_RECORD["kind"],
            "core_fields": PERSONAL_RECORD["core_fields"],
        },
    )
    if document_type.kind != PERSONAL_RECORD["kind"]:
        # Someone made a type with this code by hand, of another kind: its
        # variant would be one the portal's own rules refuse.
        raise RuntimeError(
            f"A document type with the code {PERSONAL_RECORD['code']} exists and is not a school form."
        )
    school, _ = School.objects.get_or_create(name=PERSONAL_RECORD["school"])
    Variant.objects.get_or_create(
        document_type=document_type,
        name=PERSONAL_RECORD["variant"],
        defaults={"school": school, "field_list": PERSONAL_RECORD["field_list"]},
    )


def remove(apps, schema_editor):
    # Only the variant this migration seeds is removed, never another
    # school's. One that already has a template stays, and so does its type.
    # A variant of this name that was there before the migration cannot be
    # told from the seeded one, and is removed with it.
    Variant = apps.get_model("documents", "Variant")
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant.objects.filter(
        document_type__code=PERSONAL_RECORD["code"],
        name=PERSONAL_RECORD["variant"],
        templates__isnull=True,
    ).delete()
    DocumentType.objects.filter(code=PERSONAL_RECORD["code"], variants__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0001_initial"),
        ("cases", "0002_seed_school"),
    ]
    operations = [migrations.RunPython(add, remove)]
