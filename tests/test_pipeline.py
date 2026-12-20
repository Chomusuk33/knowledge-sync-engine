from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import main
from assistant import delta
from scraper.metadata import load_metadata, save_metadata

STORE = "fileSearchStores/demo"


def article(i):
    return dict(id=i, title=f"Guide {i}", html_url=f"https://example.org/{i}",
                body="<p>Original</p>", updated_at="today")


@pytest.fixture
def job(tmp_path, monkeypatch):
    feed = [article(1), article(2)]
    records = {}
    texts, _ = main.prepare(feed, records, Counter())
    records["2"].pop("sync_pending")
    records["1"].pop("sync_pending")
    records["1"]["uploaded_hash"] = records["1"]["content_hash"]
    path = tmp_path / "metadata.json"
    save_metadata(records, path)
    client = Mock()
    api = client.file_search_stores.documents
    docs = {}

    def insert(label):
        name = STORE + "/documents/" + label
        docs[name] = SimpleNamespace(name=name, display_name=label, state="STATE_ACTIVE")
        return name

    initial = delta.plan_article("1", records["1"], texts["1"], {}, STORE)
    insert(next(iter(initial.wanted)))
    api.list.side_effect = lambda parent: list(docs.values())
    api.delete.side_effect = lambda name, config: docs.pop(name)
    monkeypatch.setattr(main, "fetch_articles", lambda limit: feed)
    monkeypatch.setattr(main, "get_client", lambda: client)
    monkeypatch.setattr(delta, "upload_chunk", lambda c, s, label, text: insert(label))
    monkeypatch.setattr(delta, "wait_for_document", lambda c, n: docs[n])

    def run(dry=False, cap=10):
        stats = Counter()
        main.run(tmp_path, STORE, dry, cap, 0, stats)
        return stats
    return feed, path, docs, run


def test_preview_no_writes(job):
    feed, path, docs, run = job
    feed.append(article(3))
    before = path.read_bytes()
    stats = run(True)
    assert stats["added"] == stats["planned_uploads"] == 1
    assert path.read_bytes() == before and len(docs) == 1
    assert not (path.parent / "articles").exists()


def test_repeated_unchanged(job):
    feed, path, docs, run = job
    for _ in range(2):
        stats = run()
        assert stats["skipped"] == 2 and stats["remote_skipped"] == 1
        assert stats["uploaded"] == stats["deleted"] == 0
    assert len(docs) == 1


def test_added_updated_skipped(job):
    feed, path, docs, run = job
    feed[0]["body"] = "Edited"
    feed.append(article(3))
    stats = run()
    assert stats["added"] == stats["updated"] == stats["skipped"] == 1
    assert stats["uploaded"] == 2 and stats["deleted"] == 1
    assert run()["remote_skipped"] == 2 and len(docs) == 2


def test_outside_scope(job):
    feed, path, docs, run = job
    feed[1]["body"] = "Updated locally"
    stats = run()
    assert stats["updated"] == 1 and stats["uploaded"] == 0
    assert load_metadata(path)["2"]["uploaded_hash"] is None


def test_cap_stops_before_writes(job):
    feed, path, docs, run = job
    feed.append(article(3))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="max-uploads"):
        run(cap=0)
    assert path.read_bytes() == before and len(docs) == 1


def test_resume_after_quota(job, monkeypatch):
    feed, path, docs, run = job
    feed.append(article(3))
    with monkeypatch.context() as m:
        m.setattr(delta, "upload_chunk", Mock(side_effect=RuntimeError("429")))
        with pytest.raises(RuntimeError):
            run()
    assert load_metadata(path)["3"]["sync_pending"]
    stats = run()
    assert stats["skipped"] == 3 and stats["uploaded"] == 1
    assert "sync_pending" not in load_metadata(path)["3"]


def test_missing_baseline(job):
    feed, path, docs, run = job
    path.unlink()
    with pytest.raises(ValueError, match="baseline"):
        run()


def test_title_rename(job):
    feed, path, docs, run = job
    run()
    old = path.parent / "articles" / load_metadata(path)["1"]["filename"]
    feed[0]["title"] = "New title"
    assert run()["updated"] == 1
    assert not old.exists() and (old.parent / "1-new-title.md").exists()
