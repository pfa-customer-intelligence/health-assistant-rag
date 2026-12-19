"""Tests T12 : exclusion des passages périmés avant génération et affichage."""

from uuid import uuid4

from ai_service.search import Reference, SearchHit, SearchResult
from backend.documents.eligibility import filter_search_result


class FakeSession:
    """Session factice : seule la version en service est validée."""

    def __init__(self, valid_ids):
        self.valid_ids = set(valid_ids)

    def scalars(self, statement):
        return list(self.valid_ids)


def hit(version_id, title):
    return SearchHit(
        passage_id=f"{version_id}:0", text=f"Extrait {title}", distance=0.1,
        reference=Reference(
            document_id=uuid4(), version_id=version_id, reference="REF",
            title=title, source="Source fictive", source_url="",
            page_start=1, page_end=1,
        ),
    )


def test_stale_passage_is_removed_and_order_preserved():
    current, withdrawn = uuid4(), uuid4()
    result = SearchResult("ok", [hit(current, "A"), hit(withdrawn, "B"), hit(current, "C")])
    filtered = filter_search_result(FakeSession([current]), result)
    assert filtered.status == "ok"
    assert [item.reference.title for item in filtered.passages] == ["A", "C"]


def test_all_stale_passages_give_no_results():
    withdrawn = uuid4()
    result = SearchResult("ok", [hit(withdrawn, "A")])
    filtered = filter_search_result(FakeSession([]), result)
    assert filtered.status == "no_results"
    assert filtered.passages == []
