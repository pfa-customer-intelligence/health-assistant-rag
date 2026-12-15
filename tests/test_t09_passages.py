"""Tests de la relecture des passages indexés (T09, T10), sur un index Chroma temporaire."""

from uuid import uuid4

import pytest

from ai_service.document_passages import passages_of_version, version_reference
from ai_service.indexing.store import PassageRecord, PassageStore
from ai_service.search import Reference
from ai_service.summarize import SourcePassage

DOCUMENT_ID = uuid4()
VERSION_ID = uuid4()
OTHER_VERSION_ID = uuid4()


def record(version_id, rank, text, page_start, page_end):
    metadata = {
        "version_id": str(version_id), "document_id": str(DOCUMENT_ID), "reference": "DOC_T01_01",
        "title": "Fiche mémo", "source": "HAS", "source_url": "https://exemple.test/fiche",
        "page_start": page_start, "page_end": page_end, "passage_index": rank,
    }
    return PassageRecord(f"{version_id}:{rank}", text, metadata)


@pytest.fixture
def store(tmp_path):
    index = PassageStore(tmp_path / "chroma", "hash")
    # Insérés dans le désordre, pour vérifier que le tri se fait sur passage_index.
    records = [
        record(VERSION_ID, 2, "troisième", 5, 6),
        record(VERSION_ID, 0, "premier", 1, 2),
        record(VERSION_ID, 1, "deuxième", 3, 4),
        record(VERSION_ID, 3, "quatrième", 7, 7),
    ]
    index.upsert_version(VERSION_ID, records, [[1.0, 0.0]] * len(records))
    other = [record(OTHER_VERSION_ID, 0, "autre version", 1, 1)]
    index.upsert_version(OTHER_VERSION_ID, other, [[0.0, 1.0]])
    return index


def test_passages_come_back_in_document_order(store):
    passages = passages_of_version(store, VERSION_ID)
    assert [p.text for p in passages] == ["premier", "deuxième", "troisième", "quatrième"]
    assert [p.passage_id for p in passages] == [f"{VERSION_ID}:{n}" for n in range(4)]


def test_other_versions_are_not_mixed_in(store):
    assert [p.text for p in passages_of_version(store, OTHER_VERSION_ID)] == ["autre version"]


def test_unknown_version_gives_no_passage(store):
    assert passages_of_version(store, uuid4()) == []


def test_reference_matches_the_search_contract(store):
    first = passages_of_version(store, VERSION_ID)[0]
    assert isinstance(first, SourcePassage)
    assert first.reference == Reference(
        document_id=DOCUMENT_ID, version_id=VERSION_ID, reference="DOC_T01_01", title="Fiche mémo",
        source="HAS", source_url="https://exemple.test/fiche", page_start=1, page_end=2,
    )


def test_page_range_keeps_overlapping_passages(store):
    # Pages 4 à 5 : le passage 1 (pages 3-4) et le passage 2 (pages 5-6) recouvrent la plage.
    passages = passages_of_version(store, VERSION_ID, first_page=4, last_page=5)
    assert [p.text for p in passages] == ["deuxième", "troisième"]


def test_first_page_only(store):
    assert [p.text for p in passages_of_version(store, VERSION_ID, first_page=7)] == ["quatrième"]


def test_last_page_only(store):
    assert [p.text for p in passages_of_version(store, VERSION_ID, last_page=2)] == ["premier"]


def test_range_without_passage_gives_empty_list(store):
    assert passages_of_version(store, VERSION_ID, first_page=50, last_page=60) == []


@pytest.mark.parametrize("first,last", [(0, 3), (None, 0), (5, 2)])
def test_invalid_page_range_is_rejected(store, first, last):
    with pytest.raises(ValueError):
        passages_of_version(store, VERSION_ID, first_page=first, last_page=last)


def test_version_reference_identifies_a_version_even_outside_the_page_range(store):
    reference = version_reference(store, VERSION_ID)
    assert reference == Reference(
        document_id=DOCUMENT_ID, version_id=VERSION_ID, reference="DOC_T01_01", title="Fiche mémo",
        source="HAS", source_url="https://exemple.test/fiche", page_start=1, page_end=2,
    )
    assert version_reference(store, uuid4()) is None
