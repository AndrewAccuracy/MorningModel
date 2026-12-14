from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from better_morning.config import GlobalConfig, LLMSettings
from better_morning.editorial.llm_summarizer import LLMSummarizer


@pytest.mark.asyncio
@pytest.mark.parametrize('finish,cause', [('length', 'output_limit'), ('stop', 'empty_response_unknown')])
async def test_empty_response_keeps_safe_provider_metadata(monkeypatch, finish, cause):
    response = SimpleNamespace(
        id='response-123', model='deepseek-reasoner',
        choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content='', reasoning_content='private'))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=8192, total_tokens=8292,
                              completion_tokens_details=SimpleNamespace(reasoning_tokens=8192)),
        _hidden_params={'additional_headers': {'x-request-id': 'request-123', 'authorization': 'secret'}},
    )
    monkeypatch.setattr('better_morning.editorial.llm_summarizer.litellm.acompletion', AsyncMock(return_value=response))
    config = GlobalConfig(llm_settings=LLMSettings(api_key='test-key'))
    diagnostic = {}
    result = await LLMSummarizer(config.llm_settings, config)._summarize_text_content(
        '', 'Return JSON', 'deepseek/deepseek-reasoner', max_tokens=8192, diagnostics=diagnostic)
    assert result == ''
    assert diagnostic['cause'] == cause
    assert diagnostic['finish_reason'] == finish
    assert diagnostic['reasoning_tokens'] == 8192
    assert diagnostic['request_id'] == 'request-123'
    assert 'private' not in str(diagnostic) and 'secret' not in str(diagnostic)


@pytest.mark.asyncio
async def test_server_error_keeps_status_without_response_body(monkeypatch):
    class ProviderError(Exception):
        status_code = 503
    monkeypatch.setattr('better_morning.editorial.llm_summarizer.litellm.acompletion',
                        AsyncMock(side_effect=ProviderError('secret server body')))
    config = GlobalConfig(llm_settings=LLMSettings(api_key='test-key'))
    diagnostic = {}
    await LLMSummarizer(config.llm_settings, config)._summarize_text_content(
        '', 'Return JSON', 'deepseek/deepseek-reasoner', diagnostics=diagnostic)
    assert diagnostic['cause'] == 'provider_server_error'
    assert diagnostic['http_status'] == 503
    assert 'secret' not in str(diagnostic)
