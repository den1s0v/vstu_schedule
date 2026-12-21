"""Регрессии по примерам из vstu_xls, PR den1s0v/vstu_xls#3."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

import pytest

from apps.common.services.timetable.utilities.normalizers import format_participant_name
from apps.panel.corrections.models import TextRewriteRule
from apps.panel.services.corrections.dictionaries import import_dictionary
from apps.panel.services.corrections.matching import get_or_create_scope
from apps.panel.services.corrections.pipeline import run_pipeline


class ReferenceEntry(TypedDict):
    code: str
    name: str
    short_names: NotRequired[list[str]]


class ExpectedMatch(TypedDict):
    normalized: str
    status: Literal["matched", "ambiguous", "not_found"]
    reference_codes: list[str]


class MatchingCase(TypedDict):
    id: str
    input: str
    entity_type: Literal["subject", "teacher"]
    expected: ExpectedMatch


class ReferenceCases(TypedDict):
    reference: dict[str, list[ReferenceEntry]]
    cases: list[MatchingCase]


FIXTURE_PATH = Path(__file__).with_name("fixtures") / "reference_matching_cases.json"
DATA: ReferenceCases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

# Варианты из расписаний, дополняющие официальные сокращения справочника.
SUBJECT_ALIASES = {
    "000000016": ("ИН. ЯЗЫК", "ИН. ЯЗ."),
    "000000046": ("БЖД",),
    "8398": ("МАШИННОЕ ОБУЧЕНИЕ и ИНС",),
}
WHITESPACE_ONLY_CASES = {
    "teacher-abramenko-different-initials",
    "subject-foreign-language-spaces",
}


def teacher_aliases(full_name: str) -> list[str]:
    surname, name, patronymic = full_name.split()
    initials = format_participant_name(surname, name, patronymic)
    return list(
        dict.fromkeys((surname, surname.replace("ё", "е"), initials, initials.replace("ё", "е")))
    )


@pytest.fixture
def reference_scope(db: None) -> str:
    scope = get_or_create_scope("reference-matching")
    for entity_type, entries in DATA["reference"].items():
        items = []
        for entry in entries:
            if entity_type == "teacher":
                aliases = teacher_aliases(entry["name"])
            else:
                aliases = [*entry.get("short_names", []), *SUBJECT_ALIASES.get(entry["code"], ())]
            items.append(
                {"external_id": entry["code"], "canonical_value": entry["name"], "aliases": aliases}
            )
        import_dictionary(
            {"entity_type": entity_type, "scope_key": scope.key, "items": items},
            rematch_unlinked=False,
        )

    TextRewriteRule.objects.bulk_create(
        [
            TextRewriteRule(
                scope=scope,
                mode=TextRewriteRule.Mode.RE_SPACES,
                search=r"^(?:доц\.|ст\.пр(?:еп)?\.|пр\.)\s*",
                replacement="",
                priority=20,
            ),
            *(
                TextRewriteRule(
                    scope=scope,
                    mode=TextRewriteRule.Mode.EXACT,
                    search=entry["name"].upper(),
                    replacement=entry["name"],
                    priority=30,
                )
                for entry in DATA["reference"]["subject"]
            ),
        ]
    )
    return scope.key


@pytest.mark.django_db
@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            case,
            id=case["id"],
            marks=pytest.mark.xfail(
                reason="L1 сохраняет очистку пробелов только при срабатывании правила",
                raises=AssertionError,
                strict=True,
            ),
        )
        if case["id"] in WHITESPACE_ONLY_CASES
        else pytest.param(case, id=case["id"])
        for case in DATA["cases"]
    ],
)
def test_reference_matching(case: MatchingCase, reference_scope: str) -> None:
    result = run_pipeline(
        case["input"],
        entity_type=case["entity_type"],
        scope_key=reference_scope,
    )

    expected = case["expected"]
    assert result.rewrite is not None
    assert result.rewrite.output_text == expected["normalized"]

    match = result.match
    assert match is not None
    assert match.created_object_id is None

    exact_candidates = {
        candidate.external_id for candidate in match.candidates if candidate.source == "exact"
    }
    assert exact_candidates == set(expected["reference_codes"])

    if expected["status"] == "matched":
        linked_codes = {
            candidate.external_id
            for candidate in match.candidates
            if candidate.correct_object_id in match.linked_object_ids
        }
        assert len(match.linked_object_ids) == 1
        assert linked_codes == exact_candidates
    elif expected["status"] == "ambiguous":
        assert match.auto_linked_object_id is None
        assert result.resolution is not None
        assert result.resolution.status == "unresolved"
        assert result.resolution.selected_object_id is None
    else:
        assert not match.linked_object_ids
