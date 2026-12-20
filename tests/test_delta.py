from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest
from assistant import delta as d

STORE = "fileSearchStores/demo"
ARTICLE = dict(id=123, title="Guide", html_url="https://example.org/123", updated_at="today")
TEXT = "# Guide\n\nArticle URL: https://example.org/123\n\n" + "first " * 445 + "\n\nlast"


def stage(records, text=TEXT):
    return d.stage_article(ARTICLE, text, "123-guide.md", records)


def plan(records, groups=None, text=TEXT):
    return d.plan_article("123", records["123"], text, groups or {}, STORE)


def doc(label):
    return Obj(display_name=label, name=STORE + "/documents/" + label, state=d.ACTIVE)


@pytest.fixture
def base(monkeypatch):
    records = {}
    assert stage(records) == "added"
    p = plan(records)
    records["123"]["uploaded_hash"] = p.digest
    records["123"].pop("sync_pending")
    groups = {"123": {k: doc(k) for k in p.wanted}}
    assert len(p.wanted) == 2
    monkeypatch.setattr(d, "upload_chunk", lambda c, s, k, t: doc(k).name)
    monkeypatch.setattr(d, "wait_for_document", lambda c, n: doc(n.split("/")[-1]))
    return records, groups, Mock()


def test_added_then_skip_after_success(base):
    records = {}
    assert stage(records) == "added"
    assert d.apply_article(base[2], plan(records), records["123"], delay=0) == (2, 0)
    assert stage(records) == "skipped"
    assert not records["123"].get("sync_pending")


def test_unchanged(base):
    r, g, client = base
    assert stage(r) == "skipped"
    assert d.apply_article(client, plan(r, g), r["123"], delay=0) == (0, 0)
    assert not client.mock_calls


def test_outside_scope(base):
    r, _, _ = base
    r["123"]["uploaded_hash"] = None
    assert stage(r, TEXT+"!") == "updated"
    assert plan(r, text=TEXT+"!") is None


def test_changed_one_chunk(base):
    r, g, c = base
    assert stage(r, TEXT+"!") == "updated"
    p = plan(r, g, TEXT+"!")
    old = g["123"][next(iter(p.obsolete))]
    assert d.apply_article(c, p, r["123"], delay=0) == (1, 1)
    c.file_search_stores.documents.delete.assert_called_once_with(
        name=old.name, config={"force": True})


def test_shorter_article(base):
    r, g, c = base
    short = TEXT.rsplit("\n\n", 1)[0]
    stage(r, short)
    assert d.apply_article(c, plan(r, g, short), r["123"], delay=0) == (0, 1)


def test_missing_remote_even_when_skipped(base):
    r, g, c = base
    g["123"].popitem()
    assert stage(r) == "skipped"
    assert d.apply_article(c, plan(r, g), r["123"], delay=0) == (1, 0)


def test_429_keeps_old_version(base, monkeypatch):
    r, g, c = base
    old = r["123"]["uploaded_hash"]
    stage(r, TEXT+"!")
    monkeypatch.setattr(d, "upload_chunk", Mock(side_effect=RuntimeError("429")))
    with pytest.raises(RuntimeError, match="429"):
        d.apply_article(c, plan(r, g, TEXT+"!"), r["123"], delay=0)
    c.file_search_stores.documents.delete.assert_not_called()
    assert r["123"]["uploaded_hash"] == old


def test_failed_new_upload_resumes(base, monkeypatch):
    r = {}
    stage(r)
    monkeypatch.setattr(d, "wait_for_document", Mock(side_effect=TimeoutError))
    with pytest.raises(TimeoutError):
        d.apply_article(base[2], plan(r), r["123"], delay=0)
    assert stage(r) == "skipped"
    assert r["123"]["sync_pending"] and r["123"]["uploaded_hash"] is None
    base[1]["123"].popitem()
    assert len(plan(r, base[1]).missing) == 1


def test_delete_failure_does_not_advance_hash(base):
    r, g, c = base
    old = r["123"]["uploaded_hash"]
    stage(r, TEXT+"!")
    c.file_search_stores.documents.delete.side_effect = RuntimeError("delete")
    with pytest.raises(RuntimeError):
        d.apply_article(c, plan(r, g, TEXT+"!"), r["123"], delay=0)
    assert r["123"]["uploaded_hash"] == old


def test_inventory_rejects_duplicate(base):
    _, g, c = base
    item = next(iter(g["123"].values()))
    c.file_search_stores.documents.list.return_value = [item, item]
    with pytest.raises(ValueError):
        d.inventory(c, STORE)
