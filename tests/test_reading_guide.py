from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bs4 import BeautifulSoup
import markdown2
import pytest

from better_morning.editorial.reading_guide import build_reading_guide, collect_stories, validate_guide, _copied
from better_morning.delivery.reading_layout import enrich_news_html, highlights_html, market_html
from better_morning.editorial.finance_weekly import FinanceWeeklyReview


NOW = datetime(2026, 11, 16, tzinfo=timezone.utc)
SUMMARIES = {
    "AI Top 15": "1. **硬件模型更新**\n来源：([实验室](https://example.com/ai))\n模型甲在PCB Gym同一基准得分25%，模型乙得分69%。原型未经过电气验证。",
    "AI Research & Safety Top 15": "1. **验证研究**\n来源：([论文](https://example.com/research))\n研究检验工具调用是否可靠。实验发现成功率达到82%。入选优势：明确验证条件。",
    "China Economy Top 15": "1. **政策调整**\n来源：([部门](https://example.com/policy))\n政策于2026年11月20日实施，覆盖制造业企业。",
    "Finance Top 15": "1. **市场变化**\n来源：([媒体](https://example.com/finance))\n利率预期变化，仍待后续通胀数据验证。",
}


def example_data():
    return {
        "highlights": [
            {"story_id": "story-0-1", "text": "模型乙的测试得分达到69%。"},
            {"story_id": "story-1-1", "text": "研究检验工具调用是否可靠。"},
            {"story_id": "story-2-1", "text": "制造业政策即将实施。"},
        ],
        "visuals": [{"story_id": "story-0-1", "kind": "bar", "title": "同一基准测试得分",
                     "columns": ["模型", "得分（%）"], "rows": [["模型甲", "25"], ["模型乙", "69"]],
                     "unit": "%", "basis": "PCB Gym同一基准"}],
        "research": [{"story_id": "story-1-1", "problem": "研究检验工具调用是否可靠。", "result": "实验发现成功率达到82%。", "limitation": ""}],
    }


def test_valid_guide_preserves_source_references_and_generates_real_png():
    stories = collect_stories(SUMMARIES, {})
    guide = validate_guide(example_data(), stories)
    assert len(guide.highlights) == 3
    assert guide.visuals[0]["chart_png"].startswith(b"\x89PNG\r\n\x1a\n")
    assert 'href="#story-0-1"' in highlights_html(guide)


@pytest.mark.parametrize("change", [
    {"rows": [["模型甲", "999"], ["模型乙", "69"]]},
    {"unit": "亿美元"},
    {"basis": "不存在的实验条件"},
    {"story_id": "invented-story"},
    {"rows": [["模型甲", "25"]]},
    {"kind": "line"},  # model names cannot masquerade as dates
])
def test_visual_rejects_fabricated_values_missing_conditions_or_wrong_units(change):
    data = example_data()
    data["visuals"][0].update(change)
    guide = validate_guide(data, collect_stories(SUMMARIES, {}))
    assert guide.visuals == []


def test_numeric_cells_match_whole_values_not_digits_inside_other_numbers():
    assert not _copied("25", "实际值为125%")
    assert not _copied("2", "值为2.5%")
    assert _copied("25", "测试成功率25%")
    assert _copied("1,250", "总数为1,250")


def test_plain_headline_is_not_replaced_by_a_bold_research_label():
    stories = collect_stories({"Research": "1. 原文标题\n[原文](https://example.com/paper)\n**研究问题：** 正文。"}, {})
    assert next(iter(stories.values())).title == "原文标题"


def test_caption_can_quote_separate_clauses_and_invalid_rows_are_not_plotted():
    data = example_data()
    data["visuals"][0]["basis"] = "PCB Gym同一基准；原型未经过电气验证"
    data["visuals"][0]["rows"].append(["模型甲", "999"])
    guide = validate_guide(data, collect_stories(SUMMARIES, {}))
    assert guide.visuals[0]["rows"] == [["模型甲", "25"], ["模型乙", "69"]]


def test_news_enrichment_keeps_every_original_character_and_all_items():
    guide = validate_guide(example_data(), collect_stories(SUMMARIES, {}))
    for collection, summary in SUMMARIES.items():
        before = BeautifulSoup(markdown2.markdown(summary), "html.parser")
        after = BeautifulSoup(enrich_news_html(str(before), collection, guide), "html.parser")
        assert len(after.select("ol > li")) == len(before.select("ol > li"))
        for added in after.select(".article-visual,.research-label,.research-caveat"):
            added.decompose()
        assert after.get_text() == before.get_text()
    research = enrich_news_html(markdown2.markdown(SUMMARIES["AI Research & Safety Top 15"]), "AI Research & Safety Top 15", guide)
    assert "研究问题" in research and "主要结果" in research
    assert "本期摘要未明确说明" in research


def test_market_chart_comes_before_explanation_and_source_table():
    review = FinanceWeeklyReview("#### 指数\n\n**走势解读：** 说明价格路径。\n\n| 日期 | 点位 |\n| --- | --- |\n| 周五 | 100 |", "WSJ", b"PNG")
    html = market_html(review, None, "Finance Top 15")
    assert html.index("<img") < html.index("走势解读") < html.index("<table")


@pytest.mark.asyncio
async def test_guide_failure_uses_sourced_navigation_without_rewriting_news():
    summarizer = SimpleNamespace(settings=SimpleNamespace(light_model="test"),
                                 _summarize_text_content=AsyncMock(return_value="[Error: unavailable]"))
    guide = await build_reading_guide(summarizer, SUMMARIES, {}, NOW)
    assert len(guide.highlights) >= 3
    assert guide.visuals == []
    assert {story.markdown for story in guide.stories.values()} == {
        summary.split("1. ", 1)[1] for summary in SUMMARIES.values()
    }




def test_removed_followup_payload_cannot_reappear_in_html_or_markdown():
    from better_morning.config import GlobalConfig, OutputSettings
    from better_morning.delivery.document_generator import DocumentGenerator

    data = example_data()
    data["watchlist"] = [{"story_id": "story-0-1", "topic": "遗留观察内容", "context": "应被忽略", "signal": "应被忽略"}]
    guide = validate_guide(data, collect_stories(SUMMARIES, {}))
    config = GlobalConfig(output_settings=OutputSettings())
    generator = DocumentGenerator(config.output_settings, config)
    html = generator.generate_email_html(SUMMARIES, NOW, reading_guide=guide)
    markdown = generator.generate_markdown_digest(SUMMARIES, {}, [], NOW, reading_guide=guide)
    assert not hasattr(guide, "watchlist")
    for output in (html, markdown):
        assert "接下来值得留意" not in output
        assert "遗留观察内容" not in output
        assert "本期重要变化" in output
    assert BeautifulSoup(html, "html.parser").select(".watchlist") == []
