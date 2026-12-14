"""Re-run editorial decisions on a saved source snapshot without mail/history writes."""

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .audit_storage import read_audit
else:
    from audit_storage import read_audit

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from scripts.send_existing_digest import load_env_file
from better_morning.config import load_collection,load_global_config
from better_morning.editorial.event_editor import EventEditor
from better_morning.editorial.event_models import Event


async def replay(args):
    snapshot = json.loads(read_audit(args.audit))
    config = load_global_config()
    # Historic replay cannot introduce present-day web evidence into an old issue.
    config.editorial_settings.verification_searches = 0
    names = set(snapshot.get("collections", [])) or {event["collection"] for event in snapshot["events"]}
    collections = [load_collection(str(path),config) for path in sorted(Path("collections").glob("*.toml"))]
    collections = [collection for collection in collections if collection.name in names]
    editor = EventEditor(collections,config,datetime.fromisoformat(snapshot["as_of"]))
    editor.audit.directory = Path("outputs/editorial") / ("replay-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    editor.sources = snapshot["sources"]
    editor.published = {key:value for key,value in editor.published.items()
        if value.get("published_at", "") < snapshot["as_of"]}
    independent = [sid for sid,source in editor.sources.items() if source.get("channel") == "independent_search"]
    try:
        if args.resume_repair:
            editor.events = [Event.model_validate(event) for event in snapshot["events"]]
            editor.audit.record("repair_replay", source_snapshot=str(args.audit),
                previous_issues=len(snapshot.get("issues", [])))
            added_ids = []
            if args.source_file:
                for source in json.loads(args.source_file.read_text(encoding="utf-8")):
                    source_id = editor.add_source({**source, "text": "", "read": False,
                        "channel": "repair_source"})
                    if await editor.read_source(source_id):
                        added_ids.append(source_id)
                    else:
                        editor.audit.hold(f"补充来源无法读取：{source['url']}")
            failed_ids = list(dict.fromkeys(match.group(1)
                for issue in snapshot.get("issues", [])
                if "事件发现未完成" in issue
                for match in [re.search(r"document ([0-9a-f]{16})", issue)] if match))
            failed_ids.extend(source_id for decision in snapshot.get("decisions", [])
                if decision.get("stage") == "inventory_batch_invalid"
                for source_id in decision.get("source_ids", []))
            # Older snapshots did not record failed batch IDs. Re-inventory every
            # unaccounted source and every extracted event source absent from the
            # saved event evidence, including partial validation of a failed batch.
            if any("事件发现未完成" in issue for issue in snapshot.get("issues", [])):
                inventoried = {d["source_id"] for d in snapshot.get("decisions", [])
                    if d.get("stage") == "source_inventory"}
                nonempty = {d["source_id"] for d in snapshot.get("decisions", [])
                    if d.get("stage") == "source_inventory" and d.get("events", 0)}
                represented = {p.source_id for event in editor.events for p in event.evidence}
                failed_ids.extend(sid for sid, source in editor.sources.items()
                    if source.get("channel") in {"rss", "independent_search"}
                    and (sid not in inventoried or sid in nonempty - represented))
            editor.audit.record("repair_discovery_sources", source_ids=sorted(set(failed_ids)))
            recovered = await editor.inventory(list(dict.fromkeys(failed_ids + added_ids)), "repair")
            editor.events = editor.consolidate(editor.events + recovered)
            recovered_ids = {event.id for event in recovered}
            failed_verification = {entry["event_id"] for entry in snapshot.get("decisions", [])
                if entry.get("stage") == "verification_error"}
            verified_children = {event.covered_by for event in editor.events
                if event.covered_by and event.verified}
            editor.attempted_verification = {event.id for event in editor.events
                if event.id not in failed_verification and event.id not in recovered_ids
                and event.id not in verified_children and not (event.selected and not event.verified)}
            await editor.organize_events()
            await editor.prepare_evidence()
            await editor.select()
            await editor.coverage_review(independent)
        elif args.resume_writing:
            editor.events = [Event.model_validate(event) for event in snapshot["events"]]
            editor.audit.entries = snapshot.get("decisions", [])
            editor.audit.issues = list(snapshot.get("issues", []))
            editor.audit.record("writing_replay", source_snapshot=str(args.audit), previous_issues=snapshot.get("issues", []))
        else:
            readable = [sid for sid,source in editor.sources.items() if source.get("read")]
            editor.events = editor.consolidate(await editor.inventory(readable,"historical_replay"))
            if not editor.events:
                raise ValueError("Replay produced no event inventory")
            await editor.organize_events()
            await editor.prepare_evidence()
            await editor.select()
            await editor.coverage_review(independent)
        if not editor.audit.issues:
            only_ids = None
            if args.resume_writing and args.only_unpassed:
                passed = {row["id"] for decision in editor.audit.entries
                    if decision.get("stage") == "draft_check"
                    for row in decision.get("checks", []) if row.get("pass") is True}
                only_ids = {event.id for event in editor.events if event.selected and event.id not in passed}
                editor.audit.record("writing_pending", count=len(only_ids), ids=sorted(only_ids))
            await editor.write_and_check(only_ids)
    except Exception as exc:
        editor.audit.hold(f"回放未完成：{type(exc).__name__}: {exc}")
    finally:
        await editor.extractor.close_browser()
        editor.audit.save(editor.events,editor.sources)
        markdown = "\n\n".join(f"## {name}\n\n{editor.render(name)[0]}" for name in names)
        (editor.audit.directory/"preview.md").write_text(markdown+"\n",encoding="utf-8")
    print(json.dumps({"directory":str(editor.audit.directory),"ready":not editor.audit.issues,
        "issues":editor.audit.issues,"selected":sum(event.selected for event in editor.events)},ensure_ascii=False))
    if editor.audit.issues:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit",type=Path,required=True)
    parser.add_argument("--env-file",type=Path,default=Path(".env.local"))
    parser.add_argument("--resume-writing",action="store_true",help="Recheck/rewrite a prepared draft instead of rerunning selection")
    parser.add_argument("--only-unpassed",action="store_true",help="With --resume-writing, rewrite only selected events without a passing fact check")
    parser.add_argument("--resume-repair",action="store_true",help="Recheck failed discovery and verification from a recent audit snapshot")
    parser.add_argument("--source-file",type=Path,help="JSON list of additional original sources to read during repair")
    args = parser.parse_args()
    load_env_file(args.env_file)
    asyncio.run(replay(args))


if __name__ == "__main__":
    main()
