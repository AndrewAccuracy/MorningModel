import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Dict, List
import asyncio
import glob

from better_morning.config import (
    load_global_config,
    load_collection,
    get_secret,
)
from better_morning.sources.rss_fetcher import RSSFetcher
from better_morning.models import Article
from better_morning.pipeline import process_collection
from better_morning.storage import save_digest_files
from better_morning.delivery.reader_email import reader_email
from better_morning.editorial.llm_summarizer import LLMSummarizer
from better_morning.delivery.document_generator import DocumentGenerator
from better_morning.editorial.finance_weekly import FinanceWeeklyReview, build_finance_weekly_review
from better_morning.editorial.reading_guide import ReadingGuide, build_reading_guide
from better_morning.editorial.event_pipeline import process_event_collections
from better_morning.editorial.event_models import commit_events


class EmailDeliveryError(RuntimeError):
    """The digest was generated, but SMTP delivery failed."""


def is_dry_run_enabled() -> bool:
    value = os.getenv("BETTER_MORNING_DRY_RUN", "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def save_local_dry_run_outputs(
    document_generator: DocumentGenerator,
    collection_summaries: Dict[str, str],
    articles_by_collection: Dict[str, List[Article]],
    fetch_reports: Dict[str, dict],
    collection_errors: Dict[str, str] | None,
    one_line_take: str | None,
    final_markdown_digest: str,
    today: datetime,
    weekly_reviews: Dict[str, FinanceWeeklyReview] | None = None,
    reading_guide: ReadingGuide | None = None,
) -> None:
    email_html = document_generator.generate_email_html(
        collection_summaries,
        today,
        fetch_reports,
        collection_errors,
        one_line_take,
        articles_by_collection,
        weekly_reviews,
        reading_guide,
    )
    markdown_path, html_path = save_digest_files(
        final_markdown_digest, email_html, today, preview=True
    )
    print(f"DRY RUN: Markdown digest saved to {markdown_path}")
    print(f"DRY RUN: HTML preview saved to {html_path}")


def save_local_delivery_fallback(
    email_html: str,
    final_markdown_digest: str,
    today: datetime,
) -> None:
    markdown_path, html_path = save_digest_files(
        final_markdown_digest, email_html, today
    )
    print(f"Digest saved to {markdown_path}")
    print(f"Email HTML preview saved to {html_path}")


async def main():
    print("Starting better-morning daily digest generation...")
    dry_run = is_dry_run_enabled()
    if dry_run:
        print("DRY RUN mode enabled: local files only, no email/GitHub output, no history writes.")

    # 1. Load global configuration
    global_config = load_global_config()
    print("Global configuration loaded successfully.")

    # 2. Process collections sequentially to respect provider limits
    collection_files = sorted(glob.glob("collections/*.toml"))
    if not collection_files:
        raise RuntimeError("No collection TOML files found; digest was not generated.")

    print(f"Found {len(collection_files)} collections to process.")

    collection_results = []
    collection_errors: Dict[str, str] = {}
    event_editor = None
    if global_config.editorial_settings.enabled:
        print("Running shared event discovery, evidence review and coverage checks...")
        collection_results, event_editor = await process_event_collections(collection_files, global_config)
    # Process collections sequentially to avoid overwhelming the LLM API
    for filepath in ([] if event_editor is not None else collection_files):
        try:
            result = await process_collection(
                filepath,
                global_config,
                persist_search_memory=not dry_run,
            )
            collection_results.append(result)
        except Exception as e:
            print(
                f"FATAL: An unexpected error occurred while processing {filepath}: {e}"
            )
            # Create a dummy result so the aggregation logic doesn't fail
            collection_name = os.path.basename(filepath).replace(".toml", "")
            # Track the error for reporting in the digest
            collection_errors[collection_name] = str(e)
            collection_results.append(
                (
                    collection_name,
                    f"[ERROR: Processing failed: {e}]",
                    [],
                    [f"Collection {collection_name} failed"],
                    {"successful": [], "failed": [], "total_feeds": 0},
                    "",
                )
            )

    # 3. Aggregate results
    collection_summaries: Dict[str, str] = {
        name: summary for name, summary, _, _, _, _ in collection_results
    }
    articles_by_collection: Dict[str, List[Article]] = {
        name: articles for name, _, articles, _, _, _ in collection_results
    }

    # Collect all unique skipped sources from all processing runs
    skipped_sources = set()
    fetch_reports = {}
    search_memory_reports: Dict[str, str] = {}
    for name, _, _, sources, fetch_report, debug_report in collection_results:
        skipped_sources.update(sources)
        fetch_reports[name] = fetch_report
        if debug_report:
            search_memory_reports[name] = debug_report

    # 4. Generate and output the final markdown digest
    today = datetime.now(ZoneInfo("Asia/Shanghai"))
    document_generator = DocumentGenerator(global_config.output_settings, global_config)
    if event_editor is not None and event_editor.audit.issues:
        note = "本地审阅稿：编辑检查尚未通过，未发送邮件。"
        markdown = document_generator.generate_markdown_digest(
            collection_summaries, articles_by_collection, [], today, fetch_reports,
            one_line_take=note,
        )
        html = document_generator.generate_email_html(
            collection_summaries, today, fetch_reports, one_line_take=note,
            articles_by_collection=articles_by_collection,
        )
        save_digest_files(markdown, html, today, preview=True)
        raise RuntimeError(f"Editorial publication held. See {event_editor.audit.directory / 'report.md'}")
    digest_context = document_generator.get_context_for_llm()
    one_line_summarizer = LLMSummarizer(
        settings=global_config.llm_settings, global_config=global_config
    )
    weekly_reviews: Dict[str, FinanceWeeklyReview] = {}
    for collection_file in collection_files:
        collection_config = load_collection(collection_file, global_config)
        if collection_config.weekly_review:
            print(f"Building weekly market and WSJ review for {collection_config.name}...")
            weekly_summarizer = LLMSummarizer(collection_config.llm_settings, global_config)
            weekly_reviews[collection_config.name] = await build_finance_weekly_review(
                weekly_summarizer, today
            )
    one_line_take = await one_line_summarizer.synthesize_one_line_take(
        collection_summaries, digest_context
    )
    reading_guide = None
    if global_config.reading_guide_enabled:
        print("Building source-backed reading guide and article tables...")
        reading_guide = await build_reading_guide(
            one_line_summarizer, collection_summaries, articles_by_collection, today
        )
    final_markdown_digest = document_generator.generate_markdown_digest(
        collection_summaries,
        articles_by_collection,
        list(skipped_sources),
        today,
        fetch_reports,
        collection_errors or None,
        one_line_take,
        search_memory_reports,
        weekly_reviews,
        reading_guide,
    )

    if event_editor is not None:
        try:
            await event_editor.check_opening_and_visuals(one_line_take,reading_guide)
        except Exception as exc:
            event_editor.audit.hold(f"导读检查未完成：{type(exc).__name__}: {exc}")
        event_editor.audit.save(event_editor.events,event_editor.sources)
        if event_editor.audit.issues:
            save_local_dry_run_outputs(document_generator,collection_summaries,
                articles_by_collection,fetch_reports,collection_errors or None,
                one_line_take,final_markdown_digest,today,weekly_reviews,reading_guide)
            raise RuntimeError(f"Editorial publication held. See {event_editor.audit.directory / 'report.md'}")

    # 5. Output the digest based on global settings
    output_type = global_config.output_settings.output_type
    delivery_completed = False

    if dry_run:
        save_local_dry_run_outputs(
            document_generator,
            collection_summaries,
            articles_by_collection,
            fetch_reports,
            collection_errors or None,
            one_line_take,
            final_markdown_digest,
            today,
            weekly_reviews,
            reading_guide,
        )
    elif os.getenv("MORNINGMODEL_WEB_ONLY") == "1":
        html = document_generator.generate_email_html(
            collection_summaries, today, fetch_reports, collection_errors or None,
            one_line_take, articles_by_collection, weekly_reviews, reading_guide,
        )
        save_digest_files(final_markdown_digest, html, today)
        delivery_completed = True
    elif output_type == "github_release":
        repo_slug = os.getenv(
            "GITHUB_REPOSITORY"
        )  # e.g., 'owner/repo' from GitHub Actions
        github_token_env = global_config.output_settings.github_token_env
        if not repo_slug or not (github_token_env and os.getenv(github_token_env)):
            print(
                "\nWARNING: GITHUB_REPOSITORY or GitHub Token environment variable not set. Skipping GitHub release. If running locally, this is expected.\n"
            )
            email_html = document_generator.generate_email_html(
                collection_summaries, today, fetch_reports,
                collection_errors or None, one_line_take,
                articles_by_collection, weekly_reviews, reading_guide,
            )
            save_local_delivery_fallback(email_html, final_markdown_digest, today)
        else:
            tag_name = f"daily-digest-{today.strftime('%Y-%m-%d')}"
            release_name = f"Daily News Digest {today.strftime('%Y-%m-%d')}"
            delivery_completed = document_generator.create_github_release(
                tag_name, release_name, final_markdown_digest, repo_slug
            )
            if event_editor is not None and not delivery_completed:
                email_html = document_generator.generate_email_html(
                    collection_summaries,today,fetch_reports,collection_errors or None,
                    one_line_take,articles_by_collection,weekly_reviews,reading_guide)
                save_local_delivery_fallback(email_html,final_markdown_digest,today)
                raise RuntimeError("GitHub release delivery failed; event history not committed.")
    elif output_type == "email":
        try:
            recipient_email = get_secret(
                global_config.output_settings.recipient_email_env, "Recipient Email"
            )
        except ValueError:
            recipient_email = None

        smtp_username_env = global_config.output_settings.smtp_username_env
        smtp_password_env = global_config.output_settings.smtp_password_env
        if (
            not recipient_email
            or not global_config.output_settings.smtp_server
            or not (smtp_username_env and os.getenv(smtp_username_env))
            or not (smtp_password_env and os.getenv(smtp_password_env))
        ):
            print(
                "\nWARNING: Email configuration (recipient, SMTP server, or credentials) is incomplete. Skipping email. If running locally, this is expected.\n"
            )
            email_html = document_generator.generate_email_html(
                collection_summaries, today, fetch_reports,
                collection_errors or None, one_line_take,
                articles_by_collection, weekly_reviews, reading_guide,
            )
            save_local_delivery_fallback(email_html, final_markdown_digest, today)
        else:
            subject = f"[MorningModel] 早安晨报 | {today.strftime('%Y-%m-%d')}"
            email_html = document_generator.generate_email_html(
                collection_summaries,
                today,
                fetch_reports,
                collection_errors or None,
                one_line_take,
                articles_by_collection,
                weekly_reviews,
                reading_guide,
            )
            save_digest_files(final_markdown_digest, email_html, today)
            message = reader_email(final_markdown_digest, email_html, today)
            sent = document_generator.send_via_email(
                subject, message, recipient_email, raw_html=True
            )
            if not sent:
                save_local_delivery_fallback(email_html, final_markdown_digest, today)
                raise EmailDeliveryError("Email digest delivery failed.")
            delivery_completed = True
    else:
        print(
            f"Warning: Unknown output type '{output_type}'. Digest only printed to console."
        )

    # Print feed processing summary
    print("\n=== FEED PROCESSING SUMMARY ===")
    total_successful = 0
    total_failed = 0
    total_articles = 0

    for collection_name, report in fetch_reports.items():
        # Handle missing or empty keys gracefully
        successful_feeds = report.get("successful", [])
        failed_feeds = report.get("failed", [])

        successful_count = len(successful_feeds)
        failed_count = len(failed_feeds)
        articles_count = sum(s.get("articles_fetched", 0) for s in successful_feeds)

        total_successful += successful_count
        total_failed += failed_count
        total_articles += articles_count

        success_rate = (
            successful_count / (successful_count + failed_count)
            if (successful_count + failed_count) > 0
            else 0
        )
        print(
            f"{collection_name}: {successful_count}/{successful_count + failed_count} feeds successful ({success_rate:.1%}) • {articles_count} articles"
        )

        if failed_count > 0:
            print(f"  Failed feeds in {collection_name}:")
            for failed_feed in failed_feeds:
                print(
                    f"    - {failed_feed.get('name', 'Unknown')}: {failed_feed.get('error', 'Unknown error')}"
                )
                print(f"      URL: {failed_feed.get('url', 'N/A')}")

    # Print collection errors if any
    if collection_errors:
        print("\n=== COLLECTION PROCESSING ERRORS ===")
        for collection_name, error_msg in collection_errors.items():
            print(f"  {collection_name}: {error_msg}")

    overall_success_rate = (
        total_successful / (total_successful + total_failed)
        if (total_successful + total_failed) > 0
        else 0
    )
    print(
        f"\nOVERALL: {total_successful}/{total_successful + total_failed} feeds successful ({overall_success_rate:.1%}) • {total_articles} total articles"
    )

    if total_failed > 0:
        print(
            f"\n⚠️  {total_failed} feeds failed. Check the detailed report in the digest for URLs to potentially remove."
        )

    if dry_run:
        print("DRY RUN: Skipping digest history and processed-article history updates.")
        return

    if event_editor is not None and not delivery_completed:
        print("Editorial draft saved locally; no events marked as published without delivery.")
        return

    # 6. Save the generated digest to history for future context
    document_generator.save_digest_to_history(collection_summaries, today)
    print(f"Saved digest to history for future context")

    # 7. Only save articles to history after digest has been successfully output
    # This ensures that if any step fails, no articles are marked as processed
    for collection_file in collection_files:
        collection_config = load_collection(collection_file, global_config)
        collection_name = collection_config.name
        if (
            collection_name in articles_by_collection
            and articles_by_collection[collection_name]
        ):
            rss_fetcher = RSSFetcher(feeds=collection_config.feeds)

            # We save the articles that were successfully summarized to history.
            # This prevents them from being re-processed in the next run.
            rss_fetcher.save_selected_articles_to_history(
                collection_name,
                articles_by_collection[collection_name],
                global_config.history_retention_days,
            )

            # Save the current digest timestamp for max_age="last-digest" functionality
            rss_fetcher.save_digest_time(collection_name, today)

            print(
                f"Saved {len(articles_by_collection[collection_name])} articles to history for {collection_name}"
            )

    if event_editor is not None:
        commit_events(event_editor.events, today)
        event_editor.audit.record("delivery_success", output_type=output_type)
        event_editor.audit.save(event_editor.events, event_editor.sources)


if __name__ == "__main__":
    asyncio.run(main())
