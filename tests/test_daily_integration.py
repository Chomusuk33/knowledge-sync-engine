"""Offline integration tests: real entry point, file IO and sync logic, fake APIs."""
import json
import sys
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest

import main
from scraper import fetcher
from scraper.metadata import load_metadata, save_metadata


def article(i, body="Original"):
    return dict(id=i, title=f"Guide {i}", updated_at="2026-12-20",
                html_url=f"https://support.optisigns.com/hc/en-us/articles/{i}",
                body=f"<p>{body}</p>")


@pytest.fixture
def daily(tmp_path, monkeypatch):
    store = "fileSearchStores/offline"
    monkeypatch.setattr(main, "DATA", tmp_path)
    monkeypatch.setenv("GEMINI_STORE_NAME", store)
    monkeypatch.setenv("GEMINI_API_KEY", "offline-example")
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(fetcher.time, "sleep", lambda seconds: None)

    feed = [article(i, "word " * (910 if i <= 10 else 500)) for i in range(1, 31)]
    feed.extend(article(i) for i in range(31, 400))
    records = {}
    texts, _ = main.prepare(feed, records, main.Counter())
    docs, events = {}, []
    state = Obj(feed=feed, docs=docs, events=events, fail_at=None, attempts=0,
                path=tmp_path / "metadata.json")

    def insert(label):
        name = store + "/documents/" + label
        assert name not in docs, "duplicate upload"
        docs[name] = Obj(name=name, display_name=label, state="STATE_ACTIVE")
        return name

    for aid, row in records.items():
        row.pop("sync_pending")
        if int(aid) <= 30:
            row["uploaded_hash"] = row["content_hash"]
            plan = main.plan_article(aid, row, texts[aid], {}, store)
            for label in plan.wanted:
                insert(label)
    assert len(docs) == 70
    save_metadata(records, state.path)

    # Keep the real fetch_articles pagination loop.
    def page(url, timeout):
        first = url == fetcher.API_URL
        payload = {"articles": feed[:200] if first else feed[200:],
                   "next_page": "offline://second" if first else None}
        return Obj(raise_for_status=lambda: None, json=lambda: payload)

    session = Mock()
    session.get.side_effect = page
    monkeypatch.setattr(fetcher.requests, "Session", lambda: session)
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)

    def upload(*, file_search_store_name, file, config):
        assert file_search_store_name == store and config["mime_type"] == "text/markdown"
        assert "Article URL: " in file.read().decode("utf-8")
        state.attempts += 1
        if state.attempts == state.fail_at:
            exc = RuntimeError("simulated quota")
            exc.code = 429
            raise exc
        name = insert(config["display_name"])
        events.append(("upload", name))
        return Obj(done=True, error=None, response=Obj(document_name=name))

    def get(name):
        events.append(("active", name))
        return docs[name]

    def delete(name, config):
        assert config == {"force": True}
        events.append(("delete", name))
        del docs[name]

    client = Mock()
    api = client.file_search_stores
    api.documents.list.side_effect = lambda parent: list(docs.values())
    api.documents.get.side_effect = get
    api.documents.delete.side_effect = delete
    api.upload_to_file_search_store.side_effect = upload
    monkeypatch.setattr(main, "get_client", lambda: client)

    def run():
        events.clear()
        code = main.main()
        report = json.loads((tmp_path / "logs/last-run.json").read_text(encoding="utf-8"))
        assert report["exit_code"] == code and report["mode"] == "APPLY"
        assert (tmp_path / "logs" / report["log"]).exists()
        return report
    state.run = run
    return state


def test_default_apply_unchanged_twice(daily):
    for _ in range(2):
        r = daily.run()
        assert r["status"] == "SUCCESS" and r["exit_code"] == 0
        assert r["fetched"] == r["skipped"] == 399
        assert r["outside"] == 369 and r["remote_skipped"] == 30
        assert r["expected"] == 70 and not daily.events
        assert r["added"] == r["updated"] == r["uploaded"] == r["deleted"] == 0


def test_update_add_then_repeat(daily):
    # Shorten a two-part article to one part and add one new article.
    daily.feed[10] = article(11, "Revised")
    daily.feed.append(article(400))
    r = daily.run()
    assert (r["added"], r["updated"], r["skipped"]) == (1, 1, 398)
    assert (r["uploaded"], r["deleted"], r["managed"]) == (2, 2, 31)
    assert [action for action, _ in daily.events] == [
        "upload", "active", "delete", "delete", "upload", "active"]
    assert all("/documents/11-part-" in name for action, name in daily.events if action == "delete")
    assert len(daily.docs) == 70
    r = daily.run()
    assert r["skipped"] == 400 and r["remote_skipped"] == 31 and not daily.events


def test_mid_article_quota_and_resume(daily):
    daily.feed.append(article(400, "word " * 500))
    daily.fail_at = 2
    r = daily.run()
    assert r["exit_code"] == 1 and r["error"]["http_code"] == 429 and r["counts_partial"]
    assert len(daily.docs) == 71 and load_metadata(daily.path)["400"]["sync_pending"]
    r = daily.run()
    assert r["status"] == "SUCCESS" and r["skipped"] == 400
    assert r["uploaded"] == 1 and r["deleted"] == 0 and len(daily.docs) == 72
    row = load_metadata(daily.path)["400"]
    assert row["uploaded_hash"] == row["content_hash"] and not row.get("sync_pending")
    assert daily.run()["remote_skipped"] == 31 and not daily.events
