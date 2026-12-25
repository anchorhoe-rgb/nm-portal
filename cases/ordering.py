"""The default order of family members: father, mother, then everyone
else from oldest to youngest. People without a birth date come last."""

import datetime

from .models import Person

_ROLE_RANK = {Person.Role.FATHER: 0, Person.Role.MOTHER: 1}


def default_order(people):
    """Return the family members (not the student) in default order."""
    family = [p for p in people if p.role != Person.Role.SELF]

    def key(p):
        return (
            _ROLE_RANK.get(p.role, 2),
            p.birth_date is None,
            p.birth_date or datetime.date.max,
            p.pk or 0,
        )

    return sorted(family, key=key)


def apply_default_order(student):
    """Number the family 1..n in default order. The student keeps 0.
    Returns True when someone's position changed."""
    moved = False
    for position, person in enumerate(default_order(student.people.all()), start=1):
        if person.sort_order != position:
            person.sort_order = position
            person.save(update_fields=["sort_order"])
            moved = True
    return moved


def place_new_person(student, person):
    """Give a newly added person their position in the family.

    A family still in default order is re-sorted. Once staff have ordered
    the family by hand, nobody else moves and the new person goes last."""
    if not student.family_order_by_hand:
        apply_default_order(student)
        return
    if person.role == Person.Role.SELF:
        return
    others = student.people.exclude(pk=person.pk).exclude(role=Person.Role.SELF)
    last = max((p.sort_order for p in others), default=0)
    person.sort_order = last + 1
    person.save(update_fields=["sort_order"])
