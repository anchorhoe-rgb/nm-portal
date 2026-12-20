from documents.filling.placeholders import (
    WORD_PARAGRAPH,
    WORD_TEXT,
    broken,
    find,
    substitute,
)

from .office import para


def test_finds_each_kind_of_placeholder():
    found = find("{{name}} {{birth_date|year}} {{family.name_en}} {{ years.2.income }}")

    assert [(p.group, p.index, p.name, p.formatter) for p in found] == [
        (None, None, "name", None),
        (None, None, "birth_date", "year"),
        ("family", None, "name_en", None),
        ("years", 2, "income", None),
    ]
    assert [p.key for p in found] == ["name", "birth_date", "family.name_en", "years.2.income"]
    assert found[3].raw == "{{ years.2.income }}"


def test_text_that_only_looks_like_a_placeholder_is_ignored():
    assert find("{name} {{Name}} {{a.b.c}} {{}} {{a b}}") == []


def test_substitute_replaces_or_leaves_alone():
    result = substitute("{{a}}-{{b}}", lambda p: "1" if p.name == "a" else None)

    assert result == "1-{{b}}"


def test_a_placeholder_split_across_runs_is_reported():
    xml = para("{{na", "me}}") + para("{{whole}}")

    problems = broken(xml, WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "{{name}} is split" in problems[0]


def test_a_placeholder_with_a_missing_brace_is_reported():
    problems = broken(para("{{name}"), WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "not written correctly" in problems[0]


def test_whole_placeholders_are_not_reported():
    assert broken(para("{{a}}", " and ", "{{b|year}}"), WORD_PARAGRAPH, WORD_TEXT) == []


def test_a_placeholder_that_names_nothing_is_reported():
    problems = broken(para("{{a.b.c}}"), WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "not written correctly" in problems[0]


def test_a_problem_gives_a_position_and_never_the_text_around_it():
    xml = para("{{fine}}") + para("Some Words Here ", "{{name}")

    problems = broken(xml, WORD_PARAGRAPH, WORD_TEXT)

    assert problems == ["A placeholder is not written correctly in text block 2 of this part."]
    assert "Some Words Here" not in problems[0]


def test_row_numbers_start_at_one():
    assert find("{{years.0.income}} {{years.00.income}}") == []
    assert [p.index for p in find("{{years.1.income}} {{years.02.income}}")] == [1, 2]

    problems = broken(para("{{years.0.income}}"), WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "not written correctly" in problems[0]
