from datetime import datetime, timezone
from html import unescape
import smtplib
import pytest
from bs4 import BeautifulSoup
from urllib.parse import parse_qs, urlparse
from unittest.mock import MagicMock
import base64

from better_morning.config import GlobalConfig, OutputSettings
from better_morning.delivery.document_generator import DocumentGenerator
from better_morning.models import Article
from better_morning.editorial.finance_weekly import FinanceWeeklyReview


def test_save_and_load_digest_history(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    global_config = GlobalConfig(
        output_settings=OutputSettings(),
        context_digest_size=2,
    )
    generator = DocumentGenerator(global_config.output_settings, global_config)

    collection_summaries = {"News": "Summary content"}
    today = datetime(2025, 1, 5, tzinfo=timezone.utc)

    generator.save_digest_to_history(collection_summaries, today)

    previous = generator.load_previous_digests()
    assert len(previous) == 1
    assert "Summary content" in previous[0]["content"]

    context = generator.get_context_for_llm()
    assert "Digest from 2025-01-05" in context


def test_parse_multiple_recipient_emails():
    global_config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(global_config.output_settings, global_config)

    recipients = generator._parse_recipient_emails(
        "one@example.com, two@example.com;three@example.com\nfour@example.com"
    )

    assert recipients == [
        "one@example.com",
        "two@example.com",
        "three@example.com",
        "four@example.com",
    ]


def test_send_via_email_returns_false_on_smtp_error(monkeypatch):
    monkeypatch.setenv("BETTER_MORNING_SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("BETTER_MORNING_SMTP_PASSWORD", "password")

    global_config = GlobalConfig(
        output_settings=OutputSettings(
            output_type="email",
            smtp_server="smtp.example.com",
            smtp_port=587,
        )
    )
    generator = DocumentGenerator(global_config.output_settings, global_config)

    def fail_smtp(*args, **kwargs):
        raise smtplib.SMTPServerDisconnected("timed out")

    monkeypatch.setattr(smtplib, "SMTP", fail_smtp)

    assert (
        generator.send_via_email(
            "Subject",
            "Body",
            "recipient@example.com",
        )
        is False
    )


def test_section_title_distinguishes_ai_research_safety():
    global_config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(global_config.output_settings, global_config)

    assert (
        generator._section_title("AI Research & Safety Top 15")
        == "AI Research & Safety Top 15"
    )
    assert generator._section_title("AI Top 15") == "AI Top 15"


@pytest.mark.parametrize("china_summary", [
    "1. **政策更新**\n中国经济摘要。",
    "No new articles found.",
    "No articles selected for fetching.",
    "No articles with extractable content.",
    "No articles with valid summaries.",
    "No content available for collection summary.",
    "[ERROR: Processing failed: unavailable]",
    "[Error: unavailable]",
    "",
])
def test_email_keeps_all_four_sections_when_china_has_no_content(china_summary):
    config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(config.output_settings, config)
    summaries = {
        "AI Top 15": "AI summary",
        "AI Research & Safety Top 15": "Research summary",
        "China Economy Top 15": china_summary,
        "Finance Top 15": "Finance summary",
    }

    html = generator.generate_email_html(summaries, datetime(2026, 11, 8))
    soup = BeautifulSoup(html, "html.parser")

    assert [node.get_text() for node in soup.select(".section-title")] == [
        "AI Top 15", "AI Research & Safety Top 15", "中国经济 Top 15", "Finance Top 15",
    ]
    china_content = soup.select(".section-content")[2].get_text()
    if china_summary.startswith(("[ERROR:", "[Error:")):
        assert "暂时无法生成" in china_content
    elif not china_summary or china_summary.startswith("No "):
        assert "本期暂无" in china_content
    else:
        assert "中国经济摘要" in china_content


def test_email_html_includes_mailto_feedback_actions(monkeypatch):
    monkeypatch.setenv("BETTER_MORNING_FEEDBACK_EMAIL", "feedback@example.com")
    global_config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(global_config.output_settings, global_config)
    article = Article(
        id="a1",
        title="OpenAI launches new agent platform",
        link="https://techcrunch.com/openai-agent",
        source_url="https://techcrunch.com/category/artificial-intelligence/feed/",
        feed_name="TechCrunch AI",
        published_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
        summary="OpenAI launches agents for enterprise workflows.",
    )

    html = generator.generate_email_html(
        {"AI Top 15": "1. **OpenAI launches new agent platform** ([Source](https://techcrunch.com/openai-agent))\nSummary"},
        datetime(2025, 1, 1, tzinfo=timezone.utc),
        articles_by_collection={"AI Top 15": [article]},
    )

    assert "article-feedback" in html
    assert "多一点" in html
    assert "少一点" in html
    assert "少来源" in html

    href_start = html.index("mailto:feedback@example.com?")
    href = unescape(html[href_start:].split('"', 1)[0])
    parsed = urlparse(href)
    params = parse_qs(parsed.query)
    body = params["body"][0]

    assert params["subject"] == ["Re: MorningModel Feedback"]
    assert body.startswith("晨报反馈：栏目=AI Top 15")
    assert "优先" in body


def test_email_uses_bold_news_titles_consistently_across_sections():
    config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(config.output_settings, config)
    summaries = {
        "AI Top 15": "1. **AI title**\n来源：([Source](https://example.com/ai))\nAI body.",
        "AI Research & Safety Top 15": "1. **Research title**\nResearch body.",
        "China Economy Top 15": "1. 【政策与经济】政策标题\n来源：([Source](https://example.com/china))\n经济正文。\n\n2. **已有加粗标题**\n第二条正文。",
        "Finance Top 15": "1. **Finance title**\nFinance body.",
    }

    soup = BeautifulSoup(
        generator.generate_email_html(summaries, datetime(2026, 11, 11)),
        "html.parser",
    )

    sections = soup.select(".section-content")
    assert [section.select_one("li strong").get_text() for section in sections] == [
        "AI title", "Research title", "【政策与经济】政策标题", "Finance title",
    ]
    china_items = sections[2].select("ol > li")
    assert len(china_items) == 2
    assert china_items[0].strong.get_text() == "【政策与经济】政策标题"
    assert "经济正文。" in china_items[0].get_text()
    assert china_items[0].a["href"] == "https://example.com/china"
    assert china_items[1].strong.get_text() == "已有加粗标题"
    assert len(china_items[1].select("strong")) == 1


def test_weekly_review_stays_in_finance_and_preserves_top_15():
    config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(config.output_settings, config)
    summaries = {name: "\n\n".join(f"{i}. **标题{i}**\n摘要。" for i in range(1, 16))
                 for name in ["AI Top 15", "China Economy Top 15", "Finance Top 15"]}
    review = FinanceWeeklyReview("#### 纳斯达克综合指数\n\n本周 +2.00%。",
                                 "#### 华尔街日报\n\n- [报道](https://www.wsj.com/story)：一句话。", b"PNG")
    reviews = {"Finance Top 15": review}
    soup = BeautifulSoup(generator.generate_email_html(summaries, datetime(2026, 11, 16),
                                                       weekly_reviews=reviews), "html.parser")
    assert len(soup.select(".section")) == 3
    finance = soup.select(".section")[-1]
    assert len(finance.select(".section-content > ol > li")) == 15
    assert finance.select_one(".weekly-review img")["src"].startswith("data:image/png;base64,")
    assert len(soup.select(".weekly-review")) == 1
    markdown = generator.generate_markdown_digest(summaries, {}, [], datetime(2026, 11, 16), weekly_reviews=reviews)
    assert "纳斯达克综合指数" in markdown and "华尔街日报" in markdown
    assert "base64" not in markdown


def test_email_embeds_chart_as_inline_related_png(monkeypatch):
    monkeypatch.setenv("BETTER_MORNING_SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("BETTER_MORNING_SMTP_PASSWORD", "password")
    config = GlobalConfig(output_settings=OutputSettings(smtp_server="smtp.example.com"))
    generator = DocumentGenerator(config.output_settings, config)
    smtp = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP", smtp)
    chart = b"\x89PNG\r\n\x1a\nchart-bytes"
    html = '<img alt="chart" src="data:image/png;base64,' + base64.b64encode(chart).decode() + '">'

    assert generator.send_via_email("Weekly", html, "reader@example.com", raw_html=True)

    message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
    assert message.get_content_type() == "multipart/related"
    parts = message.get_payload()
    assert parts[0].get_content_type() == "text/html"
    assert 'src="cid:morningmodel-chart-1"' in parts[0].get_payload(decode=True).decode()
    assert "base64," not in parts[0].get_payload(decode=True).decode()
    assert parts[1].get_content_type() == "image/png"
    assert parts[1]["Content-ID"] == "<morningmodel-chart-1>"
    assert parts[1].get_content_disposition() == "inline"
    assert parts[1].get_payload(decode=True) == chart
