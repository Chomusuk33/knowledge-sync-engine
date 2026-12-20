from types import SimpleNamespace as Obj

import pytest

from scripts.sync_metadata import sync
from scripts.upload_articles import make_plan
from scraper.metadata import generate_content_hash, load_metadata, save_metadata


@pytest.fixture
def snapshot(tmp_path):
    folder = tmp_path / "articles"
    folder.mkdir()
    path = tmp_path / "metadata.json"
    records = {}
    for i in range(399):
        aid = "360051014713" if i == 398 else str(1000 + i)
        filename = f"{aid}-guide.md"
        body = "Guide " * (920 if i < 10 else 500)
        text = f"# Guide\n\nArticle URL: https://example.com/{aid}\n\n{body}"
        (folder / filename).write_text(text, encoding="utf-8")
        records[aid] = dict(filename=filename, uploaded_hash=None, remote_id=None,
                            content_hash=generate_content_hash(text))
    save_metadata(records, path)
    store = "fileSearchStores/demo"
    labels = [k for row in make_plan(folder, 30).values() for k in row]
    docs = [Obj(name=f"{store}/documents/{i}", display_name=k, state="STATE_ACTIVE")
            for i, k in enumerate(labels)]
    def client():
        service = Obj(documents=Obj(list=lambda parent: iter(docs)))
        return Obj(file_search_stores=service, close=lambda: None)
    return path, docs, lambda apply: sync(path, folder, store, apply, client)


def test_preview_apply_repeat(snapshot):
    path, _, run = snapshot
    original = path.read_bytes()
    run(False)
    assert path.read_bytes() == original
    run(True)
    saved = path.read_bytes()
    data = load_metadata(path)
    assert sum(v["uploaded_hash"] == v["content_hash"] for v in data.values()) == 30
    assert data["360051014713"]["uploaded_hash"]
    assert data["1397"]["uploaded_hash"] is None
    run(True)
    assert path.read_bytes() == saved
    backup, = path.parent.glob("*.bak")
    assert backup.read_bytes() == original


@pytest.mark.parametrize("issue", ["missing", "duplicate", "wrong_hash", "pending", "failed", "local"])
def test_no_partial_write(snapshot, issue):
    path, docs, run = snapshot
    before = path.read_bytes()
    if issue == "missing":
        docs.pop()
    elif issue == "duplicate":
        docs[0].display_name = docs[1].display_name
    elif issue == "wrong_hash":
        docs[0].display_name += "different"
    elif issue == "local":
        (path.parent / "articles/1000-guide.md").write_text("changed")
    else:
        docs[0].state = "STATE_" + issue.upper()
    with pytest.raises(ValueError):
        run(True)
    assert path.read_bytes() == before
    assert not list(path.parent.glob("*.bak"))
