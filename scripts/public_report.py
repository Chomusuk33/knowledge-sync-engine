"""Publish an allowlisted summary of one cloud APPLY. No credentials required."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

COUNTS = (
    "fetched added updated skipped managed outside expected remote_skipped "
    "planned_uploads planned_deletes waiting completed uploaded deleted"
).split()


def summarize(raw):
    if raw["mode"] != "APPLY":
        raise ValueError("Expected APPLY")
    code = raw["exit_code"]
    if type(code) is not int or code not in (0, 1):
        raise ValueError("Invalid exit code")
    status = "FAILED" if code else "SUCCESS"
    if raw["status"] != status or raw["counts_partial"] is not bool(code):
        raise ValueError("Inconsistent status")
    start = datetime.fromisoformat(raw["started_utc"])
    if start.tzinfo is None:
        raise ValueError("Missing time zone")
    report = {
        "mode": "APPLY",
        "status": status,
        "exit_code": code,
        "started_utc": start.astimezone(timezone.utc).isoformat(),
        "counts_partial": bool(code),
    }
    for field in COUNTS:
        value = raw[field]
        if type(value) is not int or value < 0:
            raise ValueError("Invalid count")
        report[field] = value
    duration = raw["duration_seconds"]
    if type(duration) not in (int, float) or not 0 <= duration < float("inf"):
        raise ValueError("Invalid duration")
    report["duration_seconds"] = duration
    return report


def main():
    env = os.environ
    try:
        raw = json.loads(Path("data/logs/last-run.json").read_text(encoding="utf-8"))
        report = summarize(raw)
        if (report["exit_code"] == 0) != (env["PIPELINE_OUTCOME"] == "success"):
            raise ValueError("Mismatched pipeline outcome")
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        # Still allow checkpoint persistence. Never reuse an older successful report.
        report = {"mode": "APPLY", "status": "REPORT_UNAVAILABLE", "counts_partial": True}
        print("::warning::Missing or invalid APPLY report. Counts omitted.")
    report.update(
        event=env["GITHUB_EVENT_NAME"],
        run_url=f'{env["GITHUB_SERVER_URL"]}/{env["GITHUB_REPOSITORY"]}/actions/runs/{env["GITHUB_RUN_ID"]}',
        run_attempt=int(env["GITHUB_RUN_ATTEMPT"]),
        published_utc=datetime.now(timezone.utc).isoformat(),
    )
    path = Path("state/last-run.json")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f'Public report: {report["status"]} ({report["event"]})')


if __name__ == "__main__":
    main()
