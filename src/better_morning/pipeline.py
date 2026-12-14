"""Process one collection: fetch, select, extract and summarize articles."""

import asyncio
from typing import List

from .config import GlobalConfig, load_collection
from .models import Article
from .sources.rss_fetcher import RSSFetcher
from .sources.content_extractor import ContentExtractor
from .editorial.llm_summarizer import LLMSummarizer
from .delivery.document_generator import DocumentGenerator
from .memory.search_memory import SearchMemory
from .memory.feedback_memory import FeedbackMemory


async def process_collection(
    collection_path: str,
    global_config: GlobalConfig,
    persist_search_memory: bool = True,
) -> tuple[str, str, List[Article], List[str], dict, str]:
    """
    Processes a single news collection: fetches, extracts, summarizes.
    Returns the collection name, its summary, the list of summarized articles, skipped sources, and fetch report.
    """
    print(f"\n--- Processing collection: {collection_path} ---")
    collection_config = load_collection(collection_path, global_config)

    # Initialize components
    rss_fetcher = RSSFetcher(feeds=collection_config.feeds)
    content_extractor = ContentExtractor(
        settings=collection_config.content_extraction_settings
    )
    llm_summarizer = LLMSummarizer(
        settings=collection_config.llm_settings, global_config=global_config
    )

    skipped_sources = set()
    search_memory = (
        SearchMemory(
            collection_config.name,
            lookback_days=global_config.adaptive_search_lookback_days,
        )
        if global_config.adaptive_search_enabled
        else None
    )
    feedback_memory = FeedbackMemory(collection_config.name)

    try:
        # 1. Fetch new RSS articles
        new_articles = rss_fetcher.fetch_articles(
            collection_config.name, collection_config.max_age
        )
        print(f"Found {len(new_articles)} new articles for {collection_config.name}.")
        fetch_report = rss_fetcher.get_fetch_report()
        if search_memory is not None:
            search_memory.record_feed_fetch_report(fetch_report)
            search_memory.record_observed_articles(new_articles)
        if not new_articles:
            if search_memory is not None and persist_search_memory:
                search_memory.save()
            return (
                collection_config.name,
                "No new articles found.",
                [],
                [],
                fetch_report,
                search_memory.build_debug_report() if search_memory is not None else "",
            )

        # Resolve filter settings (collection defaults, overridden by feed)
        for article in new_articles:
            if not article.filter_query:
                article.filter_query = collection_config.filter_settings.filter_query
            if not article.filter_model:
                article.filter_model = collection_config.filter_settings.filter_model

        filtering_enabled = any(article.filter_query for article in new_articles)

        # 2. Get digest context from DocumentGenerator
        document_generator = DocumentGenerator(
            global_config.output_settings, global_config
        )
        digest_context = document_generator.get_context_for_llm()

        # 3. Use LLM to pre-select which articles to fetch content for.
        # This runs regardless of whether filter_query is set, reducing the
        # expensive content-extraction step from ALL articles to a manageable
        # subset (~3× the final target).  The per-article LLM filter that runs
        # after content extraction remains in place for fine-grained selection.
        articles_to_fetch = await llm_summarizer.select_articles_for_fetching(
            new_articles,
            collection_config.collection_prompt,
            digest_context,
            search_memory=search_memory,
            feedback_memory=feedback_memory,
        )
        if not articles_to_fetch:
            print(
                f"LLM did not select any articles to fetch for '{collection_config.name}'."
            )
            if search_memory is not None and persist_search_memory:
                search_memory.save()
            return (
                collection_config.name,
                "No articles selected for fetching.",
                [],
                [],
                fetch_report,
                search_memory.build_debug_report() if search_memory is not None else "",
            )

        # 3. Extract content for the selected articles with batching
        batch_size = global_config.content_extraction_batch_size
        processed_articles = []

        print(
            f"Extracting content for {len(articles_to_fetch)} selected articles in batches of {batch_size}..."
        )
        for i in range(0, len(articles_to_fetch), batch_size):
            batch = articles_to_fetch[i : i + batch_size]
            print(
                f"Processing articles {i + 1}-{min(i + batch_size, len(articles_to_fetch))} of {len(articles_to_fetch)}"
            )

            content_extraction_tasks = []
            for article in batch:
                merge_links = bool(
                    article.filter_query
                    and collection_config.content_extraction_settings.follow_article_links
                    and article.follow_article_links is not False
                )
                if merge_links:
                    article.follow_article_links = True
                content_extraction_tasks.append(
                    content_extractor.get_content(
                        article, merge_linked_content=merge_links
                    )
                )
            batch_results = await asyncio.gather(*content_extraction_tasks)

            # Flatten the results
            for article_list in batch_results:
                processed_articles.extend(article_list)

        # Track and filter sources with high failure rates
        source_stats = {}
        for article in processed_articles:
            source_url = str(article.source_url) if article.source_url else "Unknown"
            if source_url not in source_stats:
                source_stats[source_url] = {"success": 0, "failure": 0}

            # Content is defined as having either text content or raw_content (for PDFs)
            if article.content or article.raw_content:
                source_stats[source_url]["success"] += 1
            else:
                source_stats[source_url]["failure"] += 1

        for source_url, stats in source_stats.items():
            total_articles = stats["success"] + stats["failure"]
            if total_articles >= 10 and (stats["failure"] / total_articles) > 0.75:
                print(
                    f"Warning: Skipping source {source_url} due to high failure rate."
                )
                skipped_sources.add(source_url)

        if search_memory is not None:
            search_memory.record_processed_articles(processed_articles)

        articles_with_content = [
            article
            for article in processed_articles
            if (article.content or article.raw_content)
            and (
                article.source_url is None
                or str(article.source_url) not in skipped_sources
            )
        ]

        if filtering_enabled:
            print(
                f"Filtering {len(articles_with_content)} articles with LLM queries..."
            )
            filtered_articles = []
            for article in articles_with_content:
                if not article.filter_query:
                    filtered_articles.append(article)
                    continue
                include = await llm_summarizer.filter_article(
                    article,
                    filter_query=article.filter_query,
                    model_name=article.filter_model,
                )
                if include:
                    filtered_articles.append(article)

            articles_with_content = filtered_articles

        if not articles_with_content:
            if search_memory is not None and persist_search_memory:
                search_memory.save()
            return (
                collection_config.name,
                "No articles with extractable content.",
                [],
                list(skipped_sources),
                fetch_report,
                search_memory.build_debug_report() if search_memory is not None else "",
            )

        # 4. Summarize the collection and individual articles
        print(
            f"Summarizing {len(articles_with_content)} articles for {collection_config.name}..."
        )
        (
            collection_summary,
            summarized_articles,
        ) = await llm_summarizer.summarize_articles_collection(
            articles_with_content,
            collection_prompt=collection_config.collection_prompt,
            previous_digests_context=digest_context,
        )

        # Get fetch report
        debug_report = ""
        if search_memory is not None:
            scope_plan = search_memory.plan_scope(
                new_articles,
                collection_config.llm_settings.candidate_multiplier
                * collection_config.llm_settings.n_most_important_news,
            )
            search_memory.record_selected_articles(summarized_articles)
            debug_report = search_memory.build_debug_report(scope_plan)
            debug_report += "\n\n" + feedback_memory.build_debug_report()
            if persist_search_memory:
                search_memory.save()

        return (
            collection_config.name,
            collection_summary,
            summarized_articles,
            list(skipped_sources),
            fetch_report,
            debug_report,
        )
    finally:
        await content_extractor.close_browser()
