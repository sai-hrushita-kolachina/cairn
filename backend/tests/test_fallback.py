import json

import pytest

from app.agent import llm as L
from app.agent.llm import FallbackLLM, LLMError, OpenAILLM
from app.agent.loop import run_agent
from app.config import ProviderConf, get_settings


@pytest.fixture(autouse=True)
def clear_cooldown():
    L._COOLDOWN.clear()
    yield
    L._COOLDOWN.clear()


class Fake:
    def __init__(self, name, fail=None, text="ok", fail_after_delta=False, calls=None):
        self.name, self.model = name, name + "-model"
        self.fail, self.text, self.fail_after_delta = fail, text, fail_after_delta
        self.calls = calls if calls is not None else []

    def complete(self, messages, max_tokens=500):
        self.calls.append(self.name)
        if self.fail:
            raise self.fail
        return self.text

    def stream(self, messages, tools):
        self.calls.append(self.name)
        if self.fail_after_delta:
            yield "delta", "partial "
        if self.fail:
            raise self.fail
        yield "delta", self.text
        yield "message", {"content": self.text, "tool_calls": []}


def conf(name):
    return ProviderConf(name, "http://x", "k", name + "-model")


def chain(*fakes):
    return FallbackLLM([(conf(f.name), f) for f in fakes])


def test_falls_through_the_whole_chain_in_order():
    calls = []
    f = chain(Fake("gemini", LLMError("503 overloaded"), calls=calls), Fake("openai", LLMError("rate limited"), calls=calls),
              Fake("groq", text="from groq", calls=calls))
    assert f.complete([], 10) == "from groq"
    assert calls == ["gemini", "openai", "groq"]
    assert [s["to"] for s in f.drain_switches()] == ["openai", "groq"]
    assert f.active.name == "groq"


def test_stream_switch_is_reported_and_restarts_cleanly():
    f = chain(Fake("gemini", LLMError("boom"), fail_after_delta=True), Fake("openai", text="answer"))
    items = list(f.stream([], []))
    kinds = [k for k, _ in items]
    assert kinds == ["delta", "switch", "delta", "message"]  # partial text, then switch, then fresh answer
    assert items[1][1]["from"] == "gemini" and items[1][1]["to"] == "openai"


def test_failed_provider_is_skipped_by_later_runs_until_cooldown_ends():
    calls = []
    chain(Fake("gemini", LLMError("503"), calls=calls), Fake("groq", calls=calls)).complete([], 10)
    calls.clear()
    chain(Fake("gemini", calls=calls), Fake("groq", calls=calls)).complete([], 10)
    assert calls == ["groq"]  # gemini is cooling down
    L._COOLDOWN["gemini"] = 0
    calls.clear()
    chain(Fake("gemini", calls=calls), Fake("groq", calls=calls)).complete([], 10)
    assert calls == ["gemini"]  # recovered, primary is preferred again


def test_request_errors_fall_through_but_do_not_start_a_cooldown():
    f = chain(Fake("gemini", LLMError("400 bad request", "request")), Fake("groq"))
    assert f.complete([], 10) == "ok"
    assert "gemini" not in L._COOLDOWN


def test_auth_errors_cool_down_for_a_long_time():
    chain(Fake("openai", LLMError("bad key", "auth")), Fake("groq")).complete([], 10)
    assert L._COOLDOWN["openai"] - __import__("time").time() > 300


def test_all_providers_failing_gives_one_readable_error():
    f = chain(Fake("gemini", LLMError("a down")), Fake("groq", LLMError("b down")))
    with pytest.raises(LLMError) as e:
        f.complete([], 10)
    assert "gemini" in str(e.value) and "groq" in str(e.value)


def test_signature_translation_between_providers():
    msgs = [{"role": "user", "content": "x"},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "1", "type": "function", "function": {"name": "f", "arguments": "{}"}, "extra_content": {"google": {"thought_signature": "REAL"}}}]},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "2", "type": "function", "function": {"name": "f", "arguments": "{}"}}]}]
    gem = OpenAILLM(ProviderConf("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "k", "m"))
    out = gem._prepare(msgs)
    assert out[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "REAL"
    assert out[2]["tool_calls"][0]["extra_content"] == L.SKIP_SIGNATURE  # history from another provider
    oai = OpenAILLM(ProviderConf("openai", "https://api.openai.com/v1", "k", "m"))
    out = oai._prepare(msgs)
    assert all("extra_content" not in tc for m in out[1:] for tc in m["tool_calls"])
    assert "extra_content" in msgs[1]["tool_calls"][0]  # originals untouched


def test_gemini_adds_skip_signature_when_none_returned():
    from openai.types.chat.chat_completion_chunk import ChatCompletionChunk

    llm = OpenAILLM(ProviderConf("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "k", "m"))
    chunk = ChatCompletionChunk.model_validate({"id": "1", "object": "chat.completion.chunk", "created": 0, "model": "m", "choices": [
        {"index": 0, "delta": {"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "list_dir", "arguments": "{}"}}]}, "finish_reason": None}]})
    llm._call = lambda **kw: iter([chunk])
    msg = list(llm.stream([{"role": "user", "content": "x"}], [{"type": "function"}]))[-1][1]
    assert msg["tool_calls"][0]["extra_content"] == L.SKIP_SIGNATURE


def test_config_parses_order_and_skips_unconfigured(monkeypatch):
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PROVIDER_ORDER", "gemini, openai ,groq,gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    get_settings.cache_clear()
    s = get_settings()
    assert [p.name for p in s.providers] == ["gemini", "openai", "groq"]
    assert [p.name for p in s.active_providers] == ["openai", "groq"]  # gemini has no key
    assert s.provider == "openai" and s.llm_configured
    monkeypatch.setenv("PROVIDER_ORDER", "nonsense")
    get_settings.cache_clear()
    with pytest.raises(ValueError):
        get_settings()
    monkeypatch.delenv("PROVIDER_ORDER")
    get_settings.cache_clear()


def test_make_llm_without_any_key_explains_what_to_do(monkeypatch):
    monkeypatch.setenv("PROVIDER_ORDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(LLMError, match="No API key"):
        L.make_llm(get_settings())
    monkeypatch.delenv("PROVIDER_ORDER")
    get_settings.cache_clear()


def test_agent_run_survives_a_provider_outage_and_reports_it(index):
    class Scripted(Fake):
        def complete(self, messages, max_tokens=500):
            return '{"approach": "a", "steps": ["b"]}'

        def stream(self, messages, tools):
            yield "delta", "Final answer."
            yield "message", {"content": "Final answer.", "tool_calls": []}

    down = Fake("gemini", LLMError("503 Service Unavailable"), fail_after_delta=True)
    down.complete = lambda m, t=500: (_ for _ in ()).throw(LLMError("503 Service Unavailable"))
    f = chain(down, Scripted("groq"))
    ev = list(run_agent(index, "q", [], get_settings(), f))
    kinds = [e["type"] for e in ev]
    assert kinds.count("provider_switch") == 1  # plan call fails over once; the run then stays on groq (sticky)
    assert ev[-1]["type"] == "done" and ev[-1]["stats"]["model"] == "groq · groq-model"
    assert next(e for e in ev if e["type"] == "answer")["text"] == "Final answer."
