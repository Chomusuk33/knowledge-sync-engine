import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import main
from scraper.metadata import save_metadata


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA", tmp_path)
    store = "fileSearchStores/demo"
    monkeypatch.setenv("GEMINI_STORE_NAME", store)
    feed = [dict(id=1, title="Demo", html_url="https://example.org/1",
                 body="<p>Original</p>", updated_at="yesterday")]
    monkeypatch.setattr(main, "fetch_articles", lambda limit: feed)
    records = {}
    texts, _ = main.prepare(feed, records, main.Counter())
    row = records["1"]
    row.pop("sync_pending")
    row["uploaded_hash"] = row["content_hash"]
    save_metadata(records, tmp_path / "metadata.json")
    plan = main.plan_article("1", row, texts["1"], {}, store)
    label = next(iter(plan.wanted))
    cli = Mock()
    cli.file_search_stores.documents.list.return_value = [
        SimpleNamespace(display_name=label, name=store + "/documents/abc", state="STATE_ACTIVE")
    ]
    monkeypatch.setattr(main, "get_client", lambda: cli)
    def run(*args):
        monkeypatch.setattr(sys, "argv", ["main.py", *args])
        code = main.main()
        name = "last-preview.json" if "--dry-run" in args else "last-run.json"
        data = json.loads((tmp_path / "logs" / name).read_text(encoding="utf-8"))
        assert code == data["exit_code"]
        return data
    return run, feed, cli


def test_preview_keeps_real_report(job, tmp_path):
    run, _, cli = job
    result = run("--require-no-delta")
    assert result["status"] == "SUCCESS" and result["skipped"] == 1
    assert result["uploaded"] == result["deleted"] == result["exit_code"] == 0
    assert run("--dry-run")["status"] == "PREVIEW"
    saved = json.loads((tmp_path / "logs/last-run.json").read_text(encoding="utf-8"))
    assert saved == result


def test_guard_prevents_writes(job, tmp_path):
    run, feed, cli = job
    feed[0]["body"] = "Changed"
    report = run("--require-no-delta")
    assert report["exit_code"] == report["updated"] == 1
    assert report["planned_deletes"] == report["planned_uploads"] == 1
    assert not (tmp_path / "articles").exists()
    cli.file_search_stores.documents.delete.assert_not_called()
    cli.file_search_stores.upload_to_file_search_store.assert_not_called()


@pytest.mark.parametrize("code", [429, 503, 403, 404])
def test_error_summary(job, code, tmp_path):
    run, _, cli = job
    exc = RuntimeError("private-example-key")
    exc.code = code
    cli.file_search_stores.documents.list.side_effect = exc
    result = run()
    assert result["exit_code"] == 1 and result["status"] == "FAILED"
    assert result["error"]["stage"] == "store_inventory"
    assert result["error"]["http_code"] == code and result["counts_partial"]
    for file in (tmp_path / "logs").iterdir():
        assert "private-example-key" not in file.read_text(encoding="utf-8")
