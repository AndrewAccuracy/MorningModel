from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from types import SimpleNamespace

import pytest

import better_morning.main as main_module
from better_morning.config import GlobalConfig, OutputSettings
from better_morning.editorial.finance_weekly import FinanceWeeklyReview
from better_morning.editorial.reading_guide import collect_stories, validate_guide


@pytest.mark.asyncio
@pytest.mark.parametrize("weekly_enabled", [False, True])
@pytest.mark.parametrize("guide_enabled", [False, True])
@pytest.mark.parametrize("events_enabled", [False, True])
async def test_main_dry_run_saves_local_outputs_and_skips_history(tmp_path, monkeypatch, weekly_enabled, guide_enabled,events_enabled):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BETTER_MORNING_DRY_RUN", "1")

    collection_path = tmp_path / "collections" / "test.toml"
    collection_path.parent.mkdir(parents=True)
    collection_path.write_text(
        f'name = "Test"\nweekly_review = {str(weekly_enabled).lower()}\n[[feeds]]\nurl = "https://example.com/rss"\n',
        encoding="utf-8",
    )

    global_config = GlobalConfig(
        output_settings=OutputSettings(output_type="email"),
        reading_guide_enabled=guide_enabled,
    )
    global_config.editorial_settings.enabled = events_enabled

    async def fake_process_collection(filepath, config, persist_search_memory=True):
        assert persist_search_memory is False
        return (
            "Test",
            "1. **Headline** ([Source](https://example.com))\nSummary",
            [],
            [],
            {"successful": [], "failed": [], "total_feeds": 0},
            "debug report",
        )

    monkeypatch.setattr(main_module, "load_global_config", lambda: global_config)
    monkeypatch.setattr(main_module.glob, "glob", lambda pattern: [str(collection_path)])
    monkeypatch.setattr(main_module, "process_collection", fake_process_collection)
    event_editor = SimpleNamespace(audit=SimpleNamespace(issues=[],save=MagicMock()),events=[],sources={},
        check_opening_and_visuals=AsyncMock())
    event_result = await fake_process_collection(str(collection_path),global_config,persist_search_memory=False)
    monkeypatch.setattr(main_module,"process_event_collections",AsyncMock(return_value=([event_result],event_editor)))
    build_weekly = AsyncMock(return_value=FinanceWeeklyReview(
        "#### 纳斯达克综合指数\n\n本周上涨。", "#### 华尔街日报\n\n- 本周报道。", b"PNG",
    ))
    monkeypatch.setattr(main_module, "build_finance_weekly_review", build_weekly)
    guide = validate_guide({}, collect_stories({"Test": "1. **Headline** ([Source](https://example.com))\nSummary"}, {}))
    build_guide = AsyncMock(return_value=guide)
    monkeypatch.setattr(main_module, "build_reading_guide", build_guide)
    monkeypatch.setattr(
        main_module.LLMSummarizer,
        "synthesize_one_line_take",
        AsyncMock(return_value="Dry run one-line take."),
    )

    save_digest_history = MagicMock()
    monkeypatch.setattr(
        main_module.DocumentGenerator,
        "save_digest_to_history",
        save_digest_history,
    )
    send_via_email = MagicMock()
    monkeypatch.setattr(
        main_module.DocumentGenerator,
        "send_via_email",
        send_via_email,
    )

    await main_module.main()

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    markdown_path = Path(f"outputs/previews/dry-run-digest-{date_str}.md")
    html_path = Path(f"outputs/previews/dry-run-digest-{date_str}.html")

    assert markdown_path.exists()
    assert html_path.exists()
    assert "Headline" in markdown_path.read_text(encoding="utf-8")
    assert "Dry run one-line take." in html_path.read_text(encoding="utf-8")
    assert ("纳斯达克综合指数" in html_path.read_text(encoding="utf-8")) is weekly_enabled
    assert ("华尔街日报" in markdown_path.read_text(encoding="utf-8")) is weekly_enabled
    assert build_weekly.await_count == int(weekly_enabled)
    assert build_guide.await_count == int(guide_enabled)
    assert ("本期重要变化" in html_path.read_text(encoding="utf-8")) is guide_enabled
    assert "接下来值得留意" not in markdown_path.read_text(encoding="utf-8")
    assert event_editor.check_opening_and_visuals.await_count == int(events_enabled)
    save_digest_history.assert_not_called()
    send_via_email.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("credentials_present", [True, False])
@pytest.mark.parametrize("events_enabled", [False, True])
async def test_main_email_fallback_saves_both_formats(tmp_path, monkeypatch, credentials_present,events_enabled):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BETTER_MORNING_SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("BETTER_MORNING_SMTP_PASSWORD", "password")
    monkeypatch.setenv("BETTER_MORNING_RECIPIENT_EMAIL", "recipient@example.com")

    collection_path = tmp_path / "collections" / "test.toml"
    collection_path.parent.mkdir(parents=True)
    collection_path.write_text('name = "Test"\n[[feeds]]\nurl = "https://example.com/rss"\n', encoding="utf-8")

    global_config = GlobalConfig(
        output_settings=OutputSettings(
            output_type="email",
            smtp_server="smtp.example.com",
            smtp_port=587,
        ),
        reading_guide_enabled=True,
    )
    global_config.editorial_settings.enabled = events_enabled

    async def fake_process_collection(filepath, config, persist_search_memory=True):
        return (
            "Test",
            "1. **Headline** ([Source](https://example.com))\nSummary",
            [],
            [],
            {"successful": [], "failed": [], "total_feeds": 0},
            "debug report",
        )

    monkeypatch.setattr(main_module, "load_global_config", lambda: global_config)
    monkeypatch.setattr(main_module.glob, "glob", lambda pattern: [str(collection_path)])
    monkeypatch.setattr(main_module, "process_collection", fake_process_collection)
    event_editor = SimpleNamespace(audit=SimpleNamespace(issues=[],save=MagicMock()),events=[],sources={},
        check_opening_and_visuals=AsyncMock())
    event_result = await fake_process_collection(str(collection_path),global_config)
    monkeypatch.setattr(main_module,"process_event_collections",AsyncMock(return_value=([event_result],event_editor)))
    guide = validate_guide({}, collect_stories({"Test": "1. **Headline** ([Source](https://example.com))\nSummary"}, {}))
    monkeypatch.setattr(main_module, "build_reading_guide", AsyncMock(return_value=guide))
    monkeypatch.setattr(
        main_module.LLMSummarizer,
        "synthesize_one_line_take",
        AsyncMock(return_value="One-line take."),
    )

    save_digest_history = MagicMock()
    monkeypatch.setattr(
        main_module.DocumentGenerator,
        "save_digest_to_history",
        save_digest_history,
    )
    monkeypatch.setattr(
        main_module.DocumentGenerator,
        "send_via_email",
        MagicMock(return_value=False),
    )

    if credentials_present:
        with pytest.raises(RuntimeError, match="Email digest delivery failed"):
            await main_module.main()
    else:
        monkeypatch.delenv("BETTER_MORNING_SMTP_PASSWORD")
        await main_module.main()

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    markdown_path = Path(f"outputs/digests/daily-digest-{date_str}.md")
    html_path = Path(f"outputs/digests/daily-digest-{date_str}.html")

    assert markdown_path.exists()
    assert html_path.exists()
    assert "Headline" in markdown_path.read_text(encoding="utf-8")
    assert "One-line take." in html_path.read_text(encoding="utf-8")
    assert "本期重要变化" in html_path.read_text(encoding="utf-8")
    assert save_digest_history.call_count == int(not credentials_present and not events_enabled)


def test_is_dry_run_enabled(monkeypatch):
    monkeypatch.setenv("BETTER_MORNING_DRY_RUN", "true")
    assert main_module.is_dry_run_enabled() is True

    monkeypatch.setenv("BETTER_MORNING_DRY_RUN", "0")
    assert main_module.is_dry_run_enabled() is False


@pytest.mark.asyncio
async def test_editorial_hold_saves_review_draft_without_delivery_or_history(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = GlobalConfig()
    config.editorial_settings.enabled = True
    monkeypatch.setattr(main_module,"load_global_config",lambda:config)
    monkeypatch.setattr(main_module.glob,"glob",lambda _: ["collections/test.toml"])
    result = ("Test","1. **Claim** ([Source](https://example.com))\nAuthor claims a result.",[],[],
        {"successful":[],"failed":[],"total_feeds":0},"")
    editor = SimpleNamespace(audit=SimpleNamespace(issues=["Major event unresolved"],directory=Path("outputs/editorial/test")))
    monkeypatch.setattr(main_module,"process_event_collections",AsyncMock(return_value=([result],editor)))
    send = MagicMock()
    save = MagicMock()
    monkeypatch.setattr(main_module.DocumentGenerator,"send_via_email",send)
    monkeypatch.setattr(main_module.DocumentGenerator,"save_digest_to_history",save)
    with pytest.raises(RuntimeError,match="publication held"):
        await main_module.main()
    assert list(Path("outputs/previews").glob("*.html"))
    send.assert_not_called()
    save.assert_not_called()
