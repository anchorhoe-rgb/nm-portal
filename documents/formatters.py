"""How a value is written into a template: {{name|formatter}}.

Dates are always written as text in the form the template asks for. An
empty value is written as nothing, whatever the formatter."""

import datetime
from decimal import Decimal


class FormatError(Exception):
    pass


def _date(render):
    def formatter(value):
        if not isinstance(value, datetime.date):
            raise FormatError("needs a date")
        return render(value)

    formatter.for_type = "date"
    return formatter


def _upper(value):
    return str(value).upper()


_upper.for_type = "text"

FORMATTERS = {
    "year": _date(lambda d: str(d.year)),
    "month2": _date(lambda d: f"{d.month:02d}"),
    "day2": _date(lambda d: f"{d.day:02d}"),
    "ymd_slash": _date(lambda d: f"{d.year}/{d.month}/{d.day}"),
    "dmy_slash": _date(lambda d: f"{d.day}/{d.month}/{d.year}"),
    "jp_date": _date(lambda d: f"{d.year}年{d.month}月{d.day}日"),
    "upper": _upper,
}


def render(value, formatter=None):
    """The text to write for a value. `formatter` is a name from FORMATTERS."""
    if value is None or value == "":
        return ""
    if formatter is not None:
        return FORMATTERS[formatter](value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)
