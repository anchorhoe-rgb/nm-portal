"""The document types this plan ships with, and their field lists.

The seed migrations create these rows. After that the rows in the database
are the truth: an administrator can edit a field list in the admin."""


def _record(name, label, type_, path, required=False):
    return {
        "name": name,
        "label": label,
        "type": type_,
        "required": required,
        "source": {"kind": "record", "path": path},
    }


def _inner(name, label, type_="text", required=False):
    return {"name": name, "label": label, "type": type_, "required": required}


def _history(name, label, low):
    # `min` is the number of rows the form always prints, not a number the
    # student must have. The values builder (documents/context.py) pads a
    # shorter group with empty rows, so the form keeps its blank lines: one
    # for a student with no employment, two for one who never entered Japan.
    # Only a required field inside a row can stop a document, and of these
    # groups only education has one.
    return {
        "name": name,
        "label": label,
        "repeat": True,
        "min": low,
        "max": 30,
        "source": {"kind": "record", "path": name},
        "fields": [
            _inner("place_name", "Name", required=name == "education"),
            _inner("address", "Address"),
            _inner("start_date", "From", "date"),
            _inner("end_date", "To", "date"),
            _inner("end_text", "To, as printed"),
            _inner("note", "Note"),
        ],
    }


PERSONAL_RECORD = {
    "code": "personal-record",
    "name": "Personal record (履歴書)",
    "kind": "school_form",
    "core_fields": ["applicant_name", "applicant_birth_date"],
    "variant": "Edo Cultural Center",
    "school": "Edo Cultural Center",
    "field_list": [
        _record("applicant_name", "Name", "text", "applicant.name_en", required=True),
        _record(
            "applicant_birth_date", "Date of birth", "date", "applicant.birth_date", required=True
        ),
        _record("applicant_sex", "Sex", "text", "applicant.sex_label", required=True),
        _record(
            "applicant_marital", "Marital status", "text", "applicant.marital_label", required=True
        ),
        _record("applicant_address", "Address", "text", "applicant.address", required=True),
        _history("education", "Educational background", 1),
        _history("japanese_study", "Japanese language study", 1),
        _history("employment", "Occupational history", 1),
        {
            "name": "family",
            "label": "Family",
            "repeat": True,
            "min": 1,
            "max": 30,
            "source": {"kind": "record", "path": "family"},
            "fields": [
                _inner("name_en", "Name", required=True),
                _inner("relationship", "Relationship", required=True),
                _inner("birth_date", "Date of birth", "date"),
                _inner("address", "Address"),
                _inner("occupation", "Occupation"),
                _inner("marital_label", "Marital status"),
            ],
        },
        _history("japan_entries", "Past entry into Japan", 2),
    ],
}
