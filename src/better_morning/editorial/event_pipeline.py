"""Run the shared editorial session across all collections before delivery."""

import asyncio
from datetime import datetime, timezone

from better_morning.config import GlobalConfig, load_collection
from better_morning.delivery.document_generator import DocumentGenerator
from better_morning.sources.rss_fetcher import RSSFetcher
from .event_editor import EventEditor
from .event_models import plain


async def process_event_collections(collection_files: list[str], config: GlobalConfig):
    collections = [load_collection(path, config) for path in collection_files]
    editor = EventEditor(collections, config, datetime.now(timezone.utc))
    reports = {}
    try:
        # Independent discovery receives scopes and dates before RSS candidates or drafts.
        independent_ids = await editor.discover()
        print(f"Editorial discovery found {len(independent_ids)} independent source leads.")
        independent_events = await editor.inventory(independent_ids, "independent")
        if editor.balance_exhausted or editor.model_calls >= editor.settings.max_model_calls:
            raise RuntimeError("Editorial LLM budget exhausted during independent discovery")
        print(f"Editorial discovery inventoried {len(independent_events)} events.")
        rss_ids = []
        for collection in collections:
            fetcher = RSSFetcher(collection.feeds)
            articles = await asyncio.to_thread(fetcher.fetch_articles, collection.name, collection.max_age)
            reports[collection.name] = fetcher.get_fetch_report()
            editor.audit.record("rss_fetch", collection=collection.name, candidates=len(articles),
                source_limits=[{"url":str(f.url),"max_articles":f.max_articles} for f in collection.feeds])
            for article in articles:
                rss_ids.append(editor.add_source({
                    "url":str(article.link), "title":article.title,
                    "text":plain(article.content or article.summary or article.title),
                    "published_at":article.published_date.isoformat(),
                    "channel":"rss", "feed_name":article.feed_name, "read":bool(article.content),
                }, article))
        rss_ids = list(dict.fromkeys(rss_ids))
        print(f"Editorial RSS inventory starting with {len(rss_ids)} source leads.")
        rss_events = await editor.inventory(rss_ids, "rss")
        if editor.balance_exhausted or editor.model_calls >= editor.settings.max_model_calls:
            raise RuntimeError("Editorial LLM budget exhausted during RSS discovery")
        print(f"Editorial RSS inventory found {len(rss_events)} events.")
        editor.events = editor.consolidate(independent_events + rss_events)
        await editor.organize_events()
        if not editor.events:
            editor.audit.hold("没有建立可审查的事件档案")
            raise ValueError("No event inventory available for review")
        await editor.prepare_evidence()
        print(f"Editorial evidence review completed for {len(editor.events)} events.")
        # A verification lookup can discover a dated update absent from the feeds.
        # Inventory those read sources once; no unbounded recursive research loop.
        inventoried = set(independent_ids + rss_ids)
        followup_ids = [sid for sid,source in editor.sources.items() if sid not in inventoried and source.get("read")]
        if followup_ids:
            updates = await editor.inventory(followup_ids, "verification_followup")
            editor.events = editor.consolidate(editor.events + updates)
            await editor.organize_events()
            await editor.prepare_evidence()
        context = DocumentGenerator(config.output_settings, config).get_context_for_llm()
        await editor.select(context or "")
        print(f"Editorial selection chose {sum(event.selected for event in editor.events)} events.")
        await editor.coverage_review(independent_ids)
        await editor.write_and_check()
        print("Editorial writing and review completed.")
    except Exception as exc:
        editor.audit.hold(f"编辑流程未完成：{type(exc).__name__}: {exc}")
    finally:
        await editor.extractor.close_browser()
        editor.audit.save(editor.events, editor.sources)

    results = []
    for collection in collections:
        summary, articles = editor.render(collection.name)
        results.append((collection.name, summary, articles, [], reports.get(collection.name, {
            "successful":[], "failed":[], "total_feeds":len(collection.feeds),
        }), ""))
    return results, editor
