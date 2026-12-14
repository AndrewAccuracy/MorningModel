"""Fact-check drafts that were written before another parallel writer group failed."""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .audit_storage import read_audit
else:
    from audit_storage import read_audit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.send_existing_digest import load_env_file
from better_morning.config import load_collection, load_global_config
from better_morning.editorial.event_editor import EventEditor, complete_stage
from better_morning.editorial.event_models import Event


async def run(path: Path) -> None:
    data = json.loads(read_audit(path))
    config = load_global_config()
    collections = [load_collection(str(p), config) for p in sorted(Path("collections").glob("*.toml"))]
    editor = EventEditor(collections, config, datetime.fromisoformat(data["as_of"]))
    editor.events = [Event.model_validate(item) for item in data["events"]]
    editor.sources = data["sources"]
    editor.audit.entries = list(data["decisions"])
    editor.audit.issues = list(data.get("issues", []))
    editor.audit.directory = Path("outputs/editorial") / ("replay-check-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    checked = {row["id"] for decision in editor.audit.entries if decision.get("stage") == "draft_check"
               for row in decision.get("checks", [])}
    pending = [event for event in editor.events if event.selected and event.summary and event.id not in checked]
    task = """Check EACH provided summary against original read source excerpts. Return
{"checks":[{"id":"...","pass":true,"issues":["specific factual issue"]}]} for
every draft. Fail only material factual errors, duplicated developments, materially
missing facts, misleading certainty or source attribution. A specifically attributed
claim can be reported without independent proof. Do not require unreported details.
"""
    async def check_group(group):
        source_ids = {p.source_id for event in group for p in event.evidence}
        result = await editor.ask("draft_fact_checker", task, {
            "drafts": [{"id": e.id, "title": e.title, "summary": e.summary,
                        "advantage": e.advantage, "status": e.status,
                        "facts": e.facts, "gaps": e.gaps,
                        "developments": e.developments} for e in group],
            "original_sources": {sid: editor.sources[sid] | {"text": editor.sources[sid]["text"][:editor.settings.source_chars]}
                                 for sid in source_ids}}, review=True)
        rows = result.get("checks", [])
        if len(rows) != len(group) or {row.get("id") for row in rows} != {e.id for e in group}:
            raise ValueError("Checker omitted a draft")
        return rows
    try:
        groups = await complete_stage(check_group(pending[i:i+3]) for i in range(0, len(pending), 3))
        for rows in groups:
            editor.audit.record("draft_check", checks=rows, resumed=True)
    finally:
        await editor.extractor.close_browser()
        editor.audit.save(editor.events, editor.sources)
    print(json.dumps({"checked": len(pending), "directory": str(editor.audit.directory),
                      "passes": sum(row["pass"] is True for group in groups for row in group)}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", required=True, type=Path)
    args = parser.parse_args()
    load_env_file(Path(".env.local"))
    asyncio.run(run(args.audit))
