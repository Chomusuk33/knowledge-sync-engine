# OptiBot · Knowledge Sync

OptiBot answers support questions using OptiSigns articles indexed through the Gemini File Search API. The initial dataset contains **399 Markdown files**. Gemini indexed **30 articles as 70 application chunks**.

[Latest public report](https://github.com/Chomusuk33/knowledge-sync-engine/blob/sync-state/last-run.json) · [Daily job history](https://github.com/Chomusuk33/knowledge-sync-engine/actions/workflows/daily-sync.yml) · [Retrieved sources](docs/screenshots/optibot-sources.png)

## Run locally

Start in a fresh Git clone with PowerShell, Python 3.11 and Docker Desktop (Linux containers).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.sample .env
```

Set `GEMINI_API_KEY` in `.env`. Run `python -m scripts.create_store` and paste the returned `GEMINI_STORE_NAME` into `.env`. Use a dedicated store and keep `.env` private. Restore the tracked IDs and hashes once in the fresh clone. The preview reads Zendesk and Gemini without changing the store.

```powershell
New-Item -ItemType Directory data
git show origin/sync-state:state.json |
    Out-File -NoClobber -Encoding ascii data/metadata.json
docker build -t optibot .
docker run --rm --env-file .env -v "${PWD}/data:/app/data" optibot --dry-run
```

Review planned uploads and deletions before removing `--dry-run` to apply. An empty store needs all managed chunks. If uploads exceed the default cap of 10, check your quota first, then replace `--dry-run` with `--max-uploads N` (N = planned uploads). Test the YouTube answer and citations with `python -m scripts.check_assistant` after import.

## Daily sync

GitHub Actions is scheduled for **01:17 UTC daily**. Each run fetches Zendesk articles, compares SHA-256 hashes of the Markdown and uploads only missing or changed chunks. It verifies replacements before deleting obsolete chunks and saves progress on `sync-state`.

The chunker prefers paragraph breaks and splits long paragraphs at word boundaries. Each chunk contains at most **450 words** including the title and `Article URL:`, repeated for citations. Body text never overlaps.

[<img src="docs/screenshots/optibot-answer.png" width="520" alt="How do I add a YouTube video? OptiBot answers in five steps and cites the support article.">](docs/screenshots/optibot-answer.png)
