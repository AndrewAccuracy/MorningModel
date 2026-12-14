"""Deliver a reviewed editorial replay once, then record the successful issue."""

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .audit_storage import read_audit
else:
    from audit_storage import read_audit
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_if_due import load_state, save_state
from scripts.send_existing_digest import infer_smtp_settings, load_env_file
from better_morning.config import get_secret, load_collection, load_global_config
from better_morning.delivery.document_generator import DocumentGenerator
from better_morning.editorial.event_editor import EventEditor
from better_morning.editorial.event_models import Event, commit_events, contains_quote
from better_morning.editorial.finance_weekly import build_finance_weekly_review
from better_morning.editorial.llm_summarizer import LLMSummarizer
from better_morning.editorial.reading_guide import build_reading_guide
from better_morning.storage import save_digest_files
from better_morning.delivery.reader_email import reader_email


async def build_full_supplements(editor, summaries, articles, collections, config, date, one_line):
    weekly_reviews = {}
    for collection in collections:
        if collection.weekly_review:
            summarizer = LLMSummarizer(collection.llm_settings, config)
            weekly_reviews[collection.name] = await build_finance_weekly_review(summarizer, date)
    reading_guide = None
    if config.reading_guide_enabled:
        summarizer = LLMSummarizer(config.llm_settings, config)
        reading_guide = await build_reading_guide(summarizer, summaries, articles, date)
    for attempt in range(3):
        await editor.check_opening_and_visuals(one_line, reading_guide)
        if not editor.audit.issues:
            break
        last = next((entry for entry in reversed(editor.audit.entries)
                     if entry.get("stage") == "opening_and_visual_check"), {})
        affected = {story_id for issue in last.get("issues", [])
                    for story_id in re.findall(r"story-\d+-\d+", str(issue))}
        affected.update(story_id for story_id in last.get("affected_story_ids", [])
                        if isinstance(story_id, str) and re.fullmatch(r"story-\d+-\d+", story_id))
        if reading_guide is None or not affected or attempt == 2 or any(
            not issue.startswith("导读或图表存在尚未解决的事实问题：")
            for issue in editor.audit.issues
        ):
            break
        removed = 0
        for section in ("highlights", "comparisons", "visuals", "research", "market_context"):
            items = getattr(reading_guide, section)
            kept = [item for item in items if item.get("story_id") not in affected]
            removed += len(items) - len(kept)
            setattr(reading_guide, section, kept)
        if not removed:
            break
        editor.audit.record("guide_items_removed_after_fact_check", story_ids=sorted(affected),
                            removed=removed, review_issues=last.get("issues", []))
        editor.audit.issues.clear()
    if editor.audit.issues:
        editor.audit.save(editor.events, editor.sources)
        raise SystemExit("Opening or reading guide failed fact check")
    return weekly_reviews, reading_guide


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--env-file", default=Path(".env.local"), type=Path)
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--full", action="store_true", help="Include the normal weekly market review and reading guide")
    args = parser.parse_args()
    load_env_file(args.env_file)

    data = json.loads(read_audit(args.audit))
    events = [Event.model_validate(item) for item in data["events"]]
    selected = [event for event in events if event.selected]
    if not data.get("ready") or data.get("issues") or not selected:
        raise SystemExit("Editorial replay is not approved for delivery")
    counts = Counter(event.collection for event in selected)
    config = load_global_config()
    collections = [load_collection(str(path), config) for path in sorted(Path("collections").glob("*.toml"))]
    by_name = {item.name: item for item in collections}
    if set(counts) != set(by_name) or any(
        count > by_name[name].llm_settings.n_most_important_news
        for name, count in counts.items()
    ):
        raise SystemExit("Selected sections are incomplete or exceed their limits")
    sources = data["sources"]
    for event in selected:
        if not event.verified or event.covered_by or not event.summary or not event.advantage:
            raise SystemExit(f"Unfinished selected event: {event.id}")
        if not all(sources.get(p.source_id, {}).get("read") and
                   contains_quote(sources[p.source_id]["text"], p.quote)
                   for p in event.evidence):
            raise SystemExit(f"Unverified source quote: {event.id}")
    checked = {row["id"] for decision in data.get("decisions", [])
               if decision.get("stage") == "draft_check"
               for row in decision.get("checks", []) if row.get("pass") is True}
    if not {event.id for event in selected} <= checked:
        raise SystemExit("Some selected drafts have no passing fact check")

    sent_at = datetime.now(timezone.utc)
    date = sent_at.astimezone(ZoneInfo("Asia/Shanghai"))
    marker = args.audit.parent / "delivery.json"
    if marker.exists():
        raise SystemExit(f"Delivery already recorded in {marker}")
    editor = EventEditor(collections, config, datetime.fromisoformat(data["as_of"]))
    editor.events, editor.sources = events, sources
    editor.audit.entries = list(data.get("decisions", []))
    editor.audit.directory = args.audit.parent / ("full-preview-check" if args.preview_only else "full-delivery-check")
    summaries, articles = {}, {}
    for item in collections:
        summaries[item.name], articles[item.name] = editor.render(item.name)
    generator = DocumentGenerator(config.output_settings, config)
    one_line = ("本期收录经原文核验的 AI、科研、中国经济与金融市场重要进展。" if args.full
                else "补发精选版：收录通过逐条原文核验的 AI、科研、中国经济与金融市场进展。")
    weekly_reviews, reading_guide = {}, None
    if args.full:
        weekly_reviews, reading_guide = asyncio.run(build_full_supplements(
            editor, summaries, articles, collections, config, date, one_line))
        editor.audit.save(editor.events, editor.sources)
    markdown = generator.generate_markdown_digest(
        summaries, articles, [], date, one_line_take=one_line,
        weekly_reviews=weekly_reviews, reading_guide=reading_guide)
    html = generator.generate_email_html(
        summaries, date, one_line_take=one_line, articles_by_collection=articles,
        weekly_reviews=weekly_reviews, reading_guide=reading_guide)
    markdown_path, html_path = save_digest_files(markdown, html, date, preview=args.preview_only)
    if args.preview_only:
        print(json.dumps({"preview": True, "selected": len(selected),
                          "markdown": str(markdown_path), "html": str(html_path)}, ensure_ascii=False))
        return

    username = get_secret(config.output_settings.smtp_username_env, "SMTP Username")
    server, port = infer_smtp_settings(username)
    if server:
        config.output_settings.smtp_server = server
    if port:
        config.output_settings.smtp_port = port
    recipient = get_secret(config.output_settings.recipient_email_env, "Recipient Email")
    subject = (f"[Morning Brief] AI + Finance 完整周报 | {date:%Y-%m-%d}" if args.full
               else f"[Morning Brief] AI + Finance 补发精选周报 | {date:%Y-%m-%d}")
    message = reader_email(markdown, html, date)
    if not generator.send_via_email(subject, message, recipient, raw_html=True):
        raise SystemExit("Weekly digest SMTP delivery failed")
    marker.write_text(json.dumps({"sent_at": sent_at.isoformat(), "subject": subject,
                                  "selected": len(selected), "markdown": str(markdown_path),
                                  "html": str(html_path)}, ensure_ascii=False, indent=2))
    commit_events(events, date)
    generator.save_digest_to_history(summaries, date)
    state_path = Path("history/scheduler_state.json")
    state = load_state(state_path)
    state.update(last_finished_at=sent_at.isoformat(), last_success_at=sent_at.isoformat(),
                 last_exit_code=0, last_error=None)
    save_state(state_path, state)
    editor.audit.directory = args.audit.parent
    editor.audit.record("delivery_success", subject=subject, selected=len(selected))
    editor.audit.save(events, sources)
    print(json.dumps({"sent": True, "recipients": recipient, "digest": str(markdown_path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
