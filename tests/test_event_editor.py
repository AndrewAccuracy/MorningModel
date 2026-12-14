import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from better_morning.config import Collection, GlobalConfig, LLMSettings, FilterSettings, ContentExtractionSettings
from better_morning.editorial.article_selection import ArticleSelector
from better_morning.editorial.event_editor import EventEditor
from better_morning.editorial.event_models import Event, Evidence, commit_events, load_published_events
from better_morning.models import Article


NOW = datetime(2026, 11, 23, 1, tzinfo=timezone.utc)
QUOTE = "Levent Alpöge announced a proof of the Riemann hypothesis, developed with Claude."


@pytest.fixture
def editor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = GlobalConfig(llm_settings=LLMSettings(api_key="test-key"))
    config.editorial_settings.verification_searches = 0
    section = Collection(name="Research", feeds=[], llm_settings=LLMSettings(n_most_important_news=15),
        filter_settings=FilterSettings(), content_extraction_settings=ContentExtractionSettings(),
        discovery_queries=["AI scientific discovery"])
    return EventEditor([section], config, NOW)


def event(editor, **changes):
    sid = editor.add_source({"url":"https://alpo.ge/remark.pdf", "title":"Riemann hypothesis announcement",
        "text":QUOTE, "published_at":"2026-11-20T14:00:00+00:00", "read":True,"channel":"rss"})
    data = dict(subject="riemann-hypothesis", action="proof", date="2026-11-20", development="announcement",
        title="Riemann hypothesis proof announcement", collection="Research",importance=5,
        importance_reason="Potential resolution of a major open mathematical problem",
        status="claimed",evidence=[Evidence(source_id=sid,quote=QUOTE)])
    return Event(**(data | changes))


@pytest.mark.asyncio
async def test_every_role_receives_authoritative_report_clock(editor):
    editor.summarizer._summarize_text_content = AsyncMock(return_value='{"checks":[]}')
    await editor.ask("coverage_reviewer","Check dates",{})
    prompt = editor.summarizer._summarize_text_content.call_args.kwargs["prompt"]
    assert NOW.isoformat() in prompt
    assert "Do not substitute a date from model memory" in prompt
    assert editor.summarizer._summarize_text_content.call_args.kwargs["response_format"] == {"type": "json_object"}
    assert editor.summarizer._summarize_text_content.call_args.kwargs["max_tokens"] == 8192


@pytest.mark.asyncio
async def test_editorial_roles_use_light_model_and_reviews_use_reasoner(editor):
    editor.config.llm_settings.light_model = "deepseek/deepseek-chat"
    editor.config.llm_settings.reasoner_model = "deepseek/deepseek-reasoner"
    editor.summarizer._summarize_text_content = AsyncMock(return_value='{"checks":[]}')
    await editor.ask("rss_discovery", "Find events", {})
    assert editor.summarizer._summarize_text_content.call_args.kwargs["model_name"] == "deepseek/deepseek-chat"
    await editor.ask("evidence_verifier", "Check facts", {}, review=True)
    assert editor.summarizer._summarize_text_content.call_args.kwargs["model_name"] == "deepseek/deepseek-reasoner"


@pytest.mark.asyncio
async def test_invalid_json_retries_and_records_diagnostics(editor):
    editor.summarizer._summarize_text_content = AsyncMock(side_effect=["", "{", '{"checks":[]}'])
    assert await editor.ask("coverage_reviewer", "Check dates", {}) == {"checks": []}
    assert editor.summarizer._summarize_text_content.await_count == 3
    failures = [row for row in editor.audit.entries if row["stage"] == "invalid_agent_response"]
    assert [row["chars"] for row in failures] == [0, 1]


@pytest.mark.asyncio
async def test_balance_error_stops_later_editorial_calls(editor):
    editor.summarizer._summarize_text_content = AsyncMock(
        side_effect=RuntimeError("LLM provider reports insufficient balance")
    )
    with pytest.raises(RuntimeError, match="insufficient balance"):
        await editor.ask("rss_discovery", "Find events", {})
    with pytest.raises(RuntimeError, match="insufficient balance"):
        await editor.ask("rss_discovery", "Find events", {})
    assert editor.summarizer._summarize_text_content.await_count == 1


@pytest.mark.asyncio
async def test_editorial_model_call_cap(editor):
    editor.settings.max_model_calls = 1
    editor.summarizer._summarize_text_content = AsyncMock(return_value='{"checks":[]}')
    await editor.ask("coverage_reviewer", "Check dates", {})
    with pytest.raises(RuntimeError, match="call limit reached"):
        await editor.ask("coverage_reviewer", "Check dates", {})
    assert editor.summarizer._summarize_text_content.await_count == 1


@pytest.mark.asyncio
async def test_daily_call_cap_is_shared_by_replay_and_new_run(editor):
    editor.settings.max_model_calls_per_day = 1
    editor.summarizer._summarize_text_content = AsyncMock(return_value='{"checks":[]}')
    await editor.ask("rss_discovery", "Find events", {})
    replay = EventEditor(list(editor.collections.values()), editor.config, NOW)
    replay.summarizer._summarize_text_content = AsyncMock(return_value='{"checks":[]}')
    with pytest.raises(RuntimeError, match="Daily editorial LLM call limit reached"):
        await replay.ask("rss_discovery", "Find events", {})
    replay.summarizer._summarize_text_content.assert_not_awaited()


@pytest.mark.asyncio
async def test_verification_limit_applies_across_passes(editor):
    editor.settings.verifications_per_collection = 2
    editor.events = [event(editor, subject=f"distinct-event-{index}") for index in range(4)]
    verified = []

    async def record(candidate):
        verified.append(candidate.id)

    editor.verify = record
    await editor.prepare_evidence()
    await editor.prepare_evidence()
    assert len(verified) == 2
    assert editor.verification_counts["Research"] == 2


@pytest.mark.asyncio
async def test_rss_inventory_includes_every_candidate_without_duplicate_text(editor):
    editor.settings.batch_size = 12
    source_ids = [editor.add_source({
        "url": f"https://example.com/report/{index}", "title": f"Report {index}",
        "text": f"Substantive report number {index}", "read": True, "channel": "rss",
    }) for index in range(30)]
    seen = []

    async def inventory_response(**kwargs):
        payload = json.loads(kwargs["prompt"].split("INPUT DATA:\n", 1)[1])
        documents = payload["documents"]
        seen.extend(document["source_id"] for document in documents)
        assert all("discovery_excerpt" not in document for document in documents)
        return json.dumps({"documents": [
            {"source_id": document["source_id"], "exclude_reason": "test", "events": []}
            for document in documents
        ]})

    editor.summarizer._summarize_text_content = AsyncMock(side_effect=inventory_response)
    assert await editor.inventory(source_ids, "rss") == []
    assert set(seen) == set(source_ids)
    assert editor.summarizer._summarize_text_content.await_count == 3


@pytest.mark.asyncio
async def test_verification_prioritizes_unread_major_claim(editor):
    readable = event(editor, subject="readable-event", importance=5)
    unread = event(editor, subject="unread-event", importance=5)
    sid = editor.add_source({"url":"https://example.com/unread", "title":"Unconfirmed event",
        "text":"An unconfirmed event with enough discovery text to enter review.",
        "published_at":"2026-11-20T14:00:00+00:00", "read":False, "channel":"independent_search"})
    unread.evidence = [Evidence(source_id=sid, quote="An unconfirmed event with enough discovery text to enter review.")]
    editor.events = [readable, unread]
    order = []

    async def record_verification(candidate):
        order.append(candidate.subject)

    editor.verify = record_verification
    await editor.prepare_evidence()
    assert order == ["unread-event", "readable-event"]


def test_china_publication_day_does_not_show_previous_utc_day(editor):
    sid = editor.add_source({"url":"https://example.com/china-policy","title":"政策发布",
        "text":"政策公开发布的原文材料。","published_at":"2026-11-22T22:03:35+00:00","read":True,"channel":"rss"})
    assert editor.sources[sid]["publication_day"] == "2026-11-23"


def test_same_model_different_science_is_not_duplicate():
    selector = ArticleSelector(LLMSettings())
    def article(title, url):
        return Article(id=url,title=title,link=url,published_date=NOW,
            summary="Anthropic mathematician uses Claude in scientific discovery.")
    math = article("Claude helps prove the Riemann hypothesis", "https://alpo.ge/math")
    physics = article("Investigating vault particles with Claude", "https://anthropic.com/physics")
    assert not selector.is_strong_duplicate(math,physics)
    assert not selector._article_cluster_matches(math,physics)
    math.title = "Claude Opus 5 helps prove the Riemann hypothesis"
    physics.title = "Claude Opus 5 investigates vault particle structures"
    assert not selector.is_strong_duplicate(math,physics)


def test_claim_verification_correction_and_implementation_are_new_events(editor):
    claim = event(editor)
    verification = event(editor,date="2026-11-21",development="independent-verification",status="independently_verified")
    correction = event(editor,date="2026-11-22",development="correction",status="disputed")
    same = event(editor)
    assert len(editor.consolidate([claim,verification,correction,same])) == 3
    policy = event(editor,subject="margin-requirement",action="reduce",development="policy-announcement")
    implemented = event(editor,subject="margin-requirement",action="reduce",development="implementation")
    assert policy.id != implemented.id


@pytest.mark.asyncio
async def test_verified_merge_preserves_dated_developments_and_publication_history(editor):
    claim = event(editor)
    confirmation = event(editor,date="2026-11-21",development="independent-verification",status="independently_verified")
    editor.events = [claim,confirmation]
    original_ids = {claim.id,confirmation.id}
    editor.ask = AsyncMock(side_effect=[
        {"groups":[{"ids":[claim.id,confirmation.id],"subject":"riemann-hypothesis","action":"proof",
            "reason":"Same proof announcement and subsequent independent verification"}]},
        {"checks":[{"index":0,"pass":True,"reason":"Same mathematical object; preserve both dated milestones"}]},
    ])
    await editor.organize_events()
    assert claim.covered_by == confirmation.id
    assert {d["date"] for d in confirmation.developments} == {"2026-11-20","2026-11-21"}
    confirmation.selected = True
    commit_events(editor.events,NOW)
    assert original_ids <= load_published_events().keys()
    assert "evidence" in load_published_events()[confirmation.id]
    correction = event(editor,date="2026-11-22",development="correction")
    assert correction.id not in load_published_events()


@pytest.mark.asyncio
async def test_merge_reviewer_can_reject_company_based_merge(editor):
    math = event(editor)
    physics = event(editor,subject="black-hole-physics",action="solve-equations")
    editor.events = [math,physics]
    editor.ask = AsyncMock(side_effect=[
        {"groups":[{"ids":[math.id,physics.id],"subject":"claude-research","action":"research",
            "reason":"Both use the same Anthropic model for scientific research"}]},
        {"checks":[{"index":0,"pass":False,"reason":"Different scientific problems cannot be merged by model"}]},
    ])
    await editor.organize_events()
    assert not math.covered_by and not physics.covered_by
    assert not editor.audit.issues


@pytest.mark.asyncio
async def test_overlapping_merge_proposal_is_discarded_without_losing_events(editor):
    a = event(editor)
    b = event(editor, subject="different-proof")
    c = event(editor, subject="third-proof")
    editor.events = [a, b, c]
    editor.ask = AsyncMock(side_effect=[
        {"groups": [
            {"ids": [a.id, b.id], "subject": "shared-proof", "action": "verify",
             "reason": "Reports on the same concrete proof"},
            {"ids": [b.id, c.id], "subject": "other-proof", "action": "verify",
             "reason": "Overlaps the prior merge proposal"},
        ]},
        {"checks": [{"index": 0, "pass": False,
                     "reason": "The two proofs are substantively different"}]},
    ])

    await editor.organize_events()

    assert len(editor.events) == 3
    assert all(not e.covered_by for e in editor.events)
    assert any(row["stage"] == "event_merge_proposal_discarded" for row in editor.audit.entries)


@pytest.mark.asyncio
async def test_editorial_wording_note_is_passed_to_writer_without_blocking(editor):
    e = event(editor,verified=True,selected=True)
    editor.events = [e]
    editor.ask = AsyncMock(return_value={"must_include_ids":[],"issues":[{
        "severity":"editorial","event_id":e.id,"problem":"Qualification missing",
        "required_change":"Explain that formal verification differs from full mathematical exposition"}],"reason":"Coverage is adequate"})
    await editor.coverage_review([])
    assert not editor.audit.issues
    assert "formal verification" in e.gaps[-1]


@pytest.mark.asyncio
async def test_capacity_review_preserves_required_event_and_limit(editor):
    events = [event(editor, subject=f"research-topic-{index}", verified=True, selected=True)
              for index in range(16)]
    editor.events = events
    required = events[-1].id
    keep = [e.id for e in events[1:]]
    editor.ask = AsyncMock(side_effect=[
        {"selected_ids": keep},
        {"must_include_ids": [required], "issues": [], "reason": "Coverage complete"},
    ])

    await editor.coverage_review([])

    assert sum(e.selected for e in events) == 15
    assert events[-1].selected
    assert not events[0].selected
    assert not editor.audit.issues


@pytest.mark.asyncio
async def test_editor_batches_large_eligible_event_list(editor):
    events = [event(editor, subject=f"topic-{index}", verified=True)
              for index in range(18)]
    editor.events = events
    payload_sizes = []

    async def decide(role, task, payload, **kwargs):
        payload_sizes.append(len(payload["events"]))
        return {"decisions": [{"id": row["id"], "include": False,
                               "reason": "Lower priority than other verified events"}
                              for row in payload["events"]]}

    editor.ask = decide
    editor.review_rejections = AsyncMock()

    await editor.select()

    assert sorted(payload_sizes) == [3, 15]
    assert sum(row["stage"] == "editor_decision" for row in editor.audit.entries) == 18


@pytest.mark.asyncio
async def test_inventory_extracts_roundup_event_and_requires_accounting(editor):
    e = event(editor)
    sid = e.evidence[0].source_id
    editor.ask = AsyncMock(return_value={"documents":[{"source_id":sid,"events":[e.model_dump(mode="json")]}]})
    found = await editor.inventory([sid],"independent")
    assert found[0].subject == "riemann-hypothesis"
    editor.ask = AsyncMock(return_value={"documents":[]})
    assert await editor.inventory([sid],"rss") == []
    assert editor.audit.issues


@pytest.mark.asyncio
async def test_inventory_rejects_fabricated_quote(editor):
    e = event(editor)
    sid = e.evidence[0].source_id
    e.evidence[0].quote = "A completely fabricated mathematical verification statement."
    editor.ask = AsyncMock(return_value={"documents":[{"source_id":sid,"events":[e.model_dump(mode="json")]}]})
    assert await editor.inventory([sid],"rss") == []
    assert editor.audit.issues


@pytest.mark.asyncio
async def test_inventory_keeps_unread_headline_as_candidate_for_later_verification(editor):
    e = event(editor)
    sid = e.evidence[0].source_id
    editor.sources[sid]["read"] = False
    e.evidence[0].quote = "This wording is not present in the discovery snippet."
    editor.ask = AsyncMock(return_value={"documents":[{"source_id":sid,"events":[e.model_dump(mode="json")]}]})

    found = await editor.inventory([sid], "rss")

    assert len(found) == 1
    assert not found[0].verified
    assert found[0].evidence[0].quote == editor.sources[sid]["title"]
    assert any(row["stage"] == "inventory_quote_replaced" for row in editor.audit.entries)


@pytest.mark.asyncio
async def test_search_snippets_cannot_pass_evidence_verification(editor):
    e = event(editor)
    editor.read_source = AsyncMock(return_value=False)
    editor.ask = AsyncMock()
    await editor.verify(e)
    assert not e.verified
    assert "搜索摘要" in e.decision_reason
    editor.ask.assert_not_called()


@pytest.mark.asyncio
async def test_verified_claim_keeps_separate_importance_and_status(editor):
    e = event(editor)
    editor.ask = AsyncMock(return_value={"eligible":True,"status":"claimed","facts":[QUOTE],
        "evidence":[p.model_dump() for p in e.evidence],"gaps":["Independent verification pending"]})
    await editor.verify(e)
    assert e.verified and e.importance == 5 and e.status == "claimed"
    assert "Research" in editor.ask.call_args.args[2]["sections"]


@pytest.mark.asyncio
async def test_verifier_preserves_valid_quote_when_correction_is_unusable(editor):
    e = event(editor)
    sid = e.evidence[0].source_id
    first = {"eligible": True, "status": "confirmed", "facts": [QUOTE],
        "evidence": [{"source_id": sid, "quote": QUOTE},
                     {"source_id": sid, "quote": "short"}], "gaps": []}
    correction = first | {"evidence": []}
    editor.ask = AsyncMock(side_effect=[first, correction])

    await editor.verify(e)

    assert e.verified
    assert e.status == "reported"
    assert e.evidence[0].quote == QUOTE
    assert any(row["stage"] == "evidence_quote_correction_failed" for row in editor.audit.entries)


@pytest.mark.asyncio
async def test_verifier_can_correct_a_paraphrased_quote_once(editor):
    e = event(editor)
    good = {"eligible":True,"status":"claimed","facts":[QUOTE],
        "evidence":[p.model_dump() for p in e.evidence],"gaps":[]}
    bad = good | {"evidence":[{"source_id":e.evidence[0].source_id,"quote":"Paraphrased instead of verbatim supporting source text"}]}
    editor.ask = AsyncMock(side_effect=[bad,good])
    await editor.verify(e)
    assert e.verified
    assert editor.ask.await_count == 2


@pytest.mark.asyncio
async def test_major_rejection_is_rescued_or_holds_publication(editor):
    e = event(editor,verified=True)
    editor.events = [e]
    editor.ask = AsyncMock(return_value={"reviews":[{"id":e.id,"verdict":"include","reason":"Different scientific event; should not be merged by model name"}]})
    await editor.review_rejections()
    assert e.selected
    e.selected = False
    editor.ask = AsyncMock(return_value={"reviews":[{"id":e.id,"verdict":"investigate","reason":"Original announcement could not be independently read yet"}]})
    await editor.review_rejections()
    assert editor.audit.issues


@pytest.mark.asyncio
async def test_coverage_review_recovers_supported_event(editor):
    e = event(editor,verified=True)
    editor.events = [e]
    editor.ask = AsyncMock(return_value={"must_include_ids":[e.id],"issues":[],"reason":"Major event missing from the draft"})
    await editor.coverage_review([e.evidence[0].source_id])
    assert e.selected


@pytest.mark.asyncio
async def test_claim_language_cannot_be_removed_in_draft(editor):
    e = event(editor,verified=True,selected=True)
    bad = {"items":[{"id":e.id,"summary":"研究问题：探索重要数学难题的证明方式。主要结果：已经彻底解决该数学问题并获得全面认可。局限：相关材料没有详细说明研究工作中使用的计算资源和技术条件。", "advantage":"重大科学进展值得详细报道。"}]}
    with pytest.raises(ValueError,match="claim attribution"):
        editor.apply_drafts([e],bad)


@pytest.mark.asyncio
async def test_draft_fact_loss_is_revised_then_checked_again(editor):
    e = event(editor,verified=True,selected=True,facts=[QUOTE])
    editor.events = [e]
    summary = "研究问题：数学家与Claude合作探索黎曼猜想的证明。主要结果：作者声称得到了一份形式化证明，并公开相关材料。局限：当前引用材料尚未提供独立验证结果，应区分证明主张与已经核实的结论。"
    draft = {"items":[{"id":e.id,"summary":summary,"advantage":"涉及长期未解数学问题与AI科研能力的重要变化。"}]}
    editor.ask = AsyncMock(side_effect=[draft,
        {"checks":[{"id":e.id,"pass":False,"issues":["Missing the proof artifact details"]}]},draft,
        {"checks":[{"id":e.id,"pass":True,"issues":[]}]}])
    await editor.write_and_check()
    assert editor.ask.await_count == 4
    checker_payload = editor.ask.call_args_list[1].args[2]
    assert "importance_reason" not in checker_payload["drafts"][0]
    assert not editor.audit.issues
    assert "声称" in editor.render("Research")[0]


@pytest.mark.asyncio
async def test_unresolved_draft_review_is_not_silently_accepted(editor):
    e = event(editor,verified=True,selected=True)
    editor.events = [e]
    summary = "研究问题：数学家声称与Claude合作探索黎曼猜想证明。主要结果：发布了一份尚待独立验证的形式化证明主张。局限：引用材料尚未明确说明模型版本与人类参与程度，不能推断已获广泛认可。"
    draft = {"items":[{"id":e.id,"summary":summary,"advantage":"重大科学主张需要及时报道并明确验证状态。"}]}
    failure = {"checks":[{"id":e.id,"pass":False,"issues":["Unresolved unsupported fact"]}]}
    editor.ask = AsyncMock(side_effect=[draft,failure,draft,failure])
    await editor.write_and_check()
    assert editor.audit.issues


def test_audit_and_draft_do_not_mark_events_published(editor,tmp_path):
    e = event(editor,selected=True)
    editor.events = [e]
    editor.audit.save(editor.events,editor.sources)
    assert not Path("history/editorial_events.json").exists()
    report = json.loads((editor.audit.directory/"audit.json").read_text())
    assert report["events"][0]["id"] == e.id
    commit_events([e],NOW)
    assert e.id in load_published_events()
    update = event(editor,date="2026-11-21",development="independent-verification",selected=True)
    assert update.id not in load_published_events()


@pytest.mark.asyncio
async def test_discovery_does_not_receive_selected_draft_and_records_outage(editor):
    editor.search.search = AsyncMock(side_effect=RuntimeError("unavailable"))
    assert await editor.discover() == []
    assert editor.audit.issues
    query = editor.search.search.call_args.args[0]
    assert query == "AI scientific discovery"
    assert "proof announcement" not in query


@pytest.mark.asyncio
async def test_opening_cannot_upgrade_a_source_claim(editor):
    e = event(editor,verified=True,selected=True)
    editor.events = [e]
    editor.ask = AsyncMock(return_value={"pass":False,"issues":["Opening presents an unverified claim as established"]})
    await editor.check_opening_and_visuals("已解决所有数学难题",None)
    assert editor.audit.issues
    assert editor.ask.call_args.kwargs["review"] is True


@pytest.mark.asyncio
async def test_binary_proof_archives_are_not_downloaded(editor):
    sid = editor.add_source({"url":"https://example.com/riemann-proof.tar.gz","title":"Proof archive",
        "text":"","published_at":None,"read":False,"channel":"verification_link"})
    editor.extractor.get_content = AsyncMock()
    assert not await editor.read_source(sid)
    editor.extractor.get_content.assert_not_called()


@pytest.mark.asyncio
async def test_final_error_and_audit_preserve_provider_diagnostics(editor):
    async def empty_response(**kwargs):
        kwargs['diagnostics'].update(cause='output_limit', finish_reason='length',
                                     completion_tokens=8192, response_id='response-123')
        return ''
    editor.summarizer._summarize_text_content = empty_response
    with pytest.raises(ValueError, match='output_limit.*length.*8192.*response-123'):
        await editor.ask('event_merge_reviewer', 'Review merges', {}, review=True)
    records = [r for r in editor.audit.entries if r['stage'] == 'model_response']
    assert len(records) == 2
    assert all(r['diagnostics']['response_id'] == 'response-123' for r in records)


@pytest.mark.asyncio
async def test_length_retry_increases_budget_and_rejects_truncated_json(editor):
    budgets = []
    async def respond(**kwargs):
        budgets.append(kwargs['max_tokens'])
        if len(budgets) == 1:
            kwargs['diagnostics'].update(cause='output_limit', finish_reason='length')
        return '{"checks":[]}'
    editor.summarizer._summarize_text_content = respond
    assert await editor.ask('review', 'Check', {}, review=True) == {'checks': []}
    assert budgets == [16384, 32768]


@pytest.mark.asyncio
async def test_merge_review_batches_only_include_members_and_preserve_indices(editor):
    editor.settings.merge_review_batch_size = 2
    editor.events = [event(editor, subject=f'proof-{i}') for i in range(7)]
    groups = [dict(ids=[editor.events[i].id, editor.events[i+1].id], subject=f'merged-proof-{i}',
                   action='proof', reason='Same proof and its verification') for i in (0, 2, 4)]
    payloads = []
    async def ask(role, task, payload, **kwargs):
        if role == 'event_organizer':
            return {'groups': groups}
        payloads.append(payload)
        assert {e['id'] for e in payload['events']} == {i for g in payload['proposals'] for i in g['ids']}
        return {'checks': [dict(index=i, **{'pass': True}, reason='Same specific proof and dated milestone')
                           for i in range(len(payload['proposals']))]}
    editor.ask = ask
    await editor.organize_events()
    assert [len(p['proposals']) for p in payloads] == [2, 1]
    assert sum(bool(e.covered_by) for e in editor.events) == 3
    assert not editor.events[-1].covered_by


@pytest.mark.asyncio
async def test_incomplete_later_merge_batch_applies_no_merges(editor):
    editor.settings.merge_review_batch_size = 1
    editor.events = [event(editor, subject=f'proof-{i}') for i in range(4)]
    groups = [dict(ids=[editor.events[i].id, editor.events[i+1].id], subject=f'merged-proof-{i}',
                   action='proof', reason='Same proof and its verification') for i in (0, 2)]
    editor.ask = AsyncMock(side_effect=[{'groups': groups},
        {'checks': [{'index': 0, 'pass': True, 'reason': 'Same specific proof and milestone'}]}, {'checks': []}])
    with pytest.raises(ValueError, match='omitted'):
        await editor.organize_events()
    assert all(not e.covered_by and not e.developments for e in editor.events)


@pytest.mark.asyncio
async def test_normal_task_keeps_initial_budget_and_bounded_length_retries(editor):
    budgets = []
    async def respond(**kwargs):
        budgets.append(kwargs['max_tokens'])
        kwargs['diagnostics'].update(cause='output_limit', finish_reason='length')
        return ''
    editor.summarizer._summarize_text_content = respond
    with pytest.raises(ValueError, match='after 3 attempts'):
        await editor.ask('organizer', 'Check', {})
    assert budgets == [8192, 16384, 32768]
    assert editor.audit.entries[-1]['action'] == 'hold'


@pytest.mark.asyncio
async def test_non_length_invalid_json_keeps_review_budget(editor):
    editor.summarizer._summarize_text_content = AsyncMock(side_effect=['{', '{"checks":[]}'])
    await editor.ask('review', 'Check', {}, review=True)
    assert [c.kwargs['max_tokens'] for c in editor.summarizer._summarize_text_content.call_args_list] == [16384, 16384]


@pytest.mark.asyncio
async def test_incomplete_selection_splits_without_dropping_candidates(editor):
    editor.events = [event(editor, subject=f'topic-{i}', verified=True) for i in range(4)]
    async def decide(role, task, payload, **kwargs):
        rows = payload['events'] if len(payload['events']) == 1 else []
        return {'decisions': [{'id': row['id'], 'include': True, 'reason': 'Material verified event for readers'} for row in rows]}
    editor.ask = decide
    editor.review_rejections = AsyncMock()
    await editor.select()
    assert all(e.selected for e in editor.events)


@pytest.mark.asyncio
async def test_invalid_inventory_batch_splits_and_accounts_for_all_sources(editor):
    e = event(editor)
    sid = e.evidence[0].source_id
    other = editor.add_source({'url': 'https://example.com/other', 'title': 'Other report', 'text': QUOTE,
                              'read': True, 'channel': 'rss'})
    async def discover(role, task, payload, **kwargs):
        docs = payload['documents']
        return {'documents': [] if len(docs) > 1 else [
            {'source_id': docs[0]['source_id'], 'events': [], 'exclude_reason': 'No consequential new dated event'}]}
    editor.ask = discover
    assert await editor.inventory([sid, other], 'rss') == []
    assert not editor.audit.issues
    assert {d['source_id'] for d in editor.audit.entries if d['stage'] == 'source_inventory'} == {sid, other}


@pytest.mark.asyncio
async def test_incomplete_rejection_review_splits_and_keeps_all_reviews(editor):
    editor.events = [event(editor,subject=f'rejected-{i}') for i in range(3)]
    async def respond(role, task, payload, **kwargs):
        return {'reviews': [] if len(payload['rejected']) > 1 else [
            {'id': payload['rejected'][0]['id'], 'verdict':'exclude', 'reason':'No distinct supported development in this source'}]}
    editor.ask = respond
    await editor.review_rejections()
    assert not editor.audit.issues
    assert sum(d['stage']=='major_rejection_review' for d in editor.audit.entries)==3


def test_ft_verification_error_page_is_not_usable_evidence(editor):
    article = Article(id='ft-error', title='FT report', link='https://www.ft.com/content/test',
        published_date=NOW, content='Verification successful. Waiting for www.ft.com to respond Security verification Reviewing the security of your connection For help please visit help.ft.com. Error code - CG000 / 403 - Request ID - test')
    assert not ArticleSelector(editor.config.llm_settings).has_usable_source_content(article)
