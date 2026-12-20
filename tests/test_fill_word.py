import datetime

from documents.filling.values import Values
from documents.filling.word import fill_word_part

from .office import FIELDS, para, row, table

PEOPLE = [
    {"name_en": "TEST PERSON TWO", "birth_date": datetime.date(1969, 2, 11)},
    {"name_en": "TEST PERSON THREE", "birth_date": None},
]


def values(scalars=None, groups=None):
    return Values(FIELDS, scalars or {}, groups or {})


def test_replaces_placeholders_inside_text_only():
    xml = '<w:p w:rsidR="{{applicant_name}}">' + para("Name: {{applicant_name}}")[5:]

    result = fill_word_part(xml, values({"applicant_name": "TEST PERSON ONE"}))

    assert "<w:t>Name: TEST PERSON ONE</w:t>" in result
    assert 'w:rsidR="{{applicant_name}}"' in result


def test_escapes_what_it_writes():
    result = fill_word_part(para("{{applicant_name}}"), values({"applicant_name": "A & <B>"}))

    assert "<w:t>A &amp; &lt;B&gt;</w:t>" in result


def test_characters_xml_does_not_allow_are_dropped():
    # A control character pasted with the text would make Word refuse the file.
    pasted = "TEST\x0b PERSON\x00 ONE\ufffe\tA\nB"

    result = fill_word_part(para("{{applicant_name}}"), values({"applicant_name": pasted}))

    assert "<w:t>TEST PERSON ONE\tA\nB</w:t>" in result


def test_dates_are_written_piece_by_piece():
    xml = para("{{birth_date|year}}", "(Y) ", "{{birth_date|month2}}", "(M) ", "{{birth_date|day2}}")

    result = fill_word_part(xml, values({"birth_date": datetime.date(2003, 5, 17)}))

    assert "<w:t>2003</w:t>" in result and "<w:t>05</w:t>" in result and "<w:t>17</w:t>" in result


def test_a_block_of_rows_is_copied_once_per_person():
    block = row("Name", "{{family.name_en}}") + row("Born", "{{family.birth_date|year}}")
    xml = table(row("Family"), block, row("End"))

    result = fill_word_part(xml, values(groups={"family": PEOPLE}))

    assert result.count("<w:tr>") == 6
    assert result.index("TEST PERSON TWO") < result.index("1969") < result.index("TEST PERSON THREE")
    assert "{{" not in result
    assert result.index("Family") < result.index("TEST PERSON TWO")
    assert result.index("TEST PERSON THREE") < result.index("End")


def test_a_block_is_removed_when_there_is_nobody():
    xml = table(row("Family"), row("{{family.name_en}}"), row("End"))

    result = fill_word_part(xml, values(groups={"family": []}))

    assert result == table(row("Family"), row("End"))


def test_two_tables_repeat_separately():
    xml = table(row("{{family.name_en}}")) + para("between") + table(row("{{family.name_en}}"))

    result = fill_word_part(xml, values(groups={"family": PEOPLE}))

    assert result.count("TEST PERSON TWO") == 2
    assert result.count("<w:tbl>") == 2


def test_a_numbered_row_is_filled_without_copying():
    xml = table(row("{{years.1.label}}", "{{years.2.label}}", "{{years.2.income}}"))
    groups = {"years": [{"label": "2008-2009", "income": 1}, {"label": "2009-2010", "income": 2}]}

    result = fill_word_part(xml, values(groups=groups))

    assert result == table(row("2008-2009", "2009-2010", "2"))


def test_an_unknown_placeholder_is_left_as_it_is():
    assert fill_word_part(para("{{shoe_size}}"), values()) == para("{{shoe_size}}")


def test_a_value_that_looks_like_a_placeholder_is_printed_as_typed():
    people = [{"name_en": "{{applicant_name}}", "birth_date": None}]
    xml = table(row("{{family.name_en}}", "{{applicant_name}}")) + para("{{applicant_name}}")

    result = fill_word_part(xml, values({"applicant_name": "{{birth_date|year}}"}, {"family": people}))

    assert result == table(row("{{applicant_name}}", "{{birth_date|year}}")) + para("{{birth_date|year}}")


def test_text_around_the_rows_is_filled_too():
    xml = para("{{applicant_name}}") + table(row("{{applicant_name}}"), row("{{family.name_en}}")) + para("{{applicant_name}}")

    result = fill_word_part(xml, values({"applicant_name": "TEST PERSON ONE"}, {"family": PEOPLE}))

    assert result.count("TEST PERSON ONE") == 3
    assert "{{" not in result
