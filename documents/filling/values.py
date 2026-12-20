"""The values a template is filled with, and how each placeholder reads them."""

import re

from documents.fieldlist import SYSTEM_FIELDS, is_group
from documents.formatters import render

# Characters XML 1.0 does not allow, such as a control character pasted
# from a scan's text layer. One of them would make Word refuse the file.
_FORBIDDEN = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


class Values:
    """`scalars` maps a field name to its value; `groups` maps a group name
    to a list of rows, each a dict. Values are Python values: text, a date,
    an int, a Decimal or None."""

    def __init__(self, field_list, scalars, groups):
        self.scalars = scalars
        self.groups = groups
        self.scalar_types = dict(SYSTEM_FIELDS)
        self.group_types = {}
        self.group_max = {}
        for field in field_list:
            if is_group(field):
                self.group_types[field["name"]] = {f["name"]: f["type"] for f in field["fields"]}
                self.group_max[field["name"]] = field["max"]
            else:
                self.scalar_types[field["name"]] = field["type"]

    def type_of(self, placeholder):
        """The field type a placeholder names, or None when there is no such field."""
        if placeholder.group is None:
            return self.scalar_types.get(placeholder.name)
        return self.group_types.get(placeholder.group, {}).get(placeholder.name)

    def get(self, placeholder, row=None):
        """The value for a placeholder. `row` is the current row when the
        placeholder is {{group.field}} inside a repeating table row."""
        if placeholder.group is None:
            return self.scalars.get(placeholder.name)
        if placeholder.index is None:
            return None if row is None else row.get(placeholder.name)
        rows = self.groups.get(placeholder.group, [])
        if placeholder.index > len(rows):
            return None
        return rows[placeholder.index - 1].get(placeholder.name)

    def text(self, placeholder, row=None):
        """The text to write for a placeholder, or None to leave it alone."""
        if self.type_of(placeholder) is None:
            return None
        return _FORBIDDEN.sub("", render(self.get(placeholder, row), placeholder.formatter))
