"""LLM adapters and the multi-provider fallback orchestrator"""
import copy
import json
import logging
import re
import threading
import time

from ..config import ProviderConf, Settings

log = logging.getLogger("cairn.llm")

SKIP_SIGNATURE = {"google": {"thought_signature": "skip_thought_signature_validator"}}
COOLDOWN_SECONDS = {"transient": 45, "auth": 600, "config": 600, "request": 0}
_COOLDOWN: dict = {}  # provider name -> unix time until which it is skipped (shared across requests)
_LOCK = threading.Lock()


class LLMError(RuntimeError):
    """kind: transient (overload/rate limit/network) | auth (bad key) | config (bad model) | request (bad request)."""

    def __init__(self, message: str, kind: str = "transient"):
        super().__init__(message)
        self.kind = kind


class OpenAILLM:
    def __init__(self, conf: ProviderConf, max_attempts: int = 5):
        from openai import OpenAI

        self.conf = conf
        self.name = conf.name
        self.model = conf.model
        self.max_attempts = max_attempts
        self.is_gemini = conf.name == "gemini" or "generativelanguage.googleapis.com" in conf.base_url
        self.client = OpenAI(base_url=conf.base_url or None, api_key=conf.api_key or "none", timeout=90, max_retries=0)

    # Gemini 3.x signs tool calls and wants the signature back; other providers reject unknown fields.
    def _prepare(self, messages: list) -> list:
        out = []
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                m = copy.deepcopy(m)
                for tc in m["tool_calls"]:
                    if self.is_gemini:
                        tc.setdefault("extra_content", SKIP_SIGNATURE)
                    else:
                        tc.pop("extra_content", None)
            out.append(m)
        return out

    def _call(self, **kw):
        import openai

        if "messages" in kw:
            kw["messages"] = self._prepare(kw["messages"])
        if self.conf.reasoning:
            kw.setdefault("reasoning_effort", self.conf.reasoning)
        delay = 1.5
        for attempt in range(self.max_attempts):
            try:
                return self.client.chat.completions.create(model=self.model, **kw)
            except (openai.AuthenticationError, openai.PermissionDeniedError) as e:
                raise LLMError(f"{self.name}: API key rejected or not permitted.", "auth") from e
            except openai.NotFoundError as e:
                raise LLMError(f"{self.name}: model '{self.model}' was not found.", "config") from e
            except (openai.RateLimitError, openai.APIConnectionError, openai.APITimeoutError, openai.InternalServerError) as e:
                if attempt == self.max_attempts - 1:
                    detail = getattr(e, "message", str(e))[:240]
                    log.warning("%s call failed: %r", self.name, e)
                    raise LLMError(f"{self.name} unavailable ({e.__class__.__name__}): {detail}", "transient") from e
                time.sleep(delay)
                delay *= 2.5
            except openai.APIStatusError as e:
                raise LLMError(f"{self.name} error {e.status_code}: {str(e)[:300]}", "request") from e

    def complete(self, messages, max_tokens=500) -> str:
        r = self._call(messages=messages, max_tokens=max_tokens, temperature=0)
        return r.choices[0].message.content or ""

    def stream(self, messages, tools):
        """Yield ("delta", text) while generating, then ("message", {"content", "tool_calls"})."""
        extra = {"tools": tools, "tool_choice": "auto"} if tools else {}
        resp = self._call(messages=messages, temperature=0.1, stream=True, **extra)
        content, calls = [], {}
        try:
            for chunk in resp:
                if not chunk.choices:
                    continue
                d = chunk.choices[0].delta
                if d.content:
                    content.append(d.content)
                    yield "delta", d.content
                for tc in d.tool_calls or []:
                    slot = calls.setdefault(tc.index if tc.index is not None else len(calls), {"id": "", "name": "", "arguments": ""})
                    extra_content = getattr(tc, "extra_content", None) or (getattr(tc, "model_extra", None) or {}).get("extra_content")
                    if extra_content:  # Gemini 3.x signed reasoning
                        slot["extra_content"] = extra_content
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function:
                        slot["name"] += tc.function.name or ""
                        slot["arguments"] += tc.function.arguments or ""
        except Exception as e:  # noqa: BLE001 - connection dropped mid-stream
            raise LLMError(f"{self.name}: stream interrupted ({e.__class__.__name__})", "transient") from e
        tool_calls = []
        for n, (_, c) in enumerate(sorted(calls.items())):
            call = {"id": c["id"] or f"call_{int(time.time() * 1000)}_{n}", "name": c["name"], "arguments": c["arguments"] or "{}"}
            if c.get("extra_content"):
                call["extra_content"] = c["extra_content"]
            elif self.is_gemini and c["name"]:
                log.warning("No thought_signature returned for %s; using skip_thought_signature_validator", c["name"])
                call["extra_content"] = SKIP_SIGNATURE
            tool_calls.append(call)
        yield "message", {"content": "".join(content), "tool_calls": tool_calls}


class DemoLLM:
    """Scripted agent: search -> read top hit -> cited answer. Lets you see the whole UI with no API key."""

    name = "demo"
    model = "demo-scripted-agent"

    def __init__(self, delay: float = 0.012):
        self.delay = delay

    def complete(self, messages, max_tokens=500) -> str:
        return json.dumps({"approach": "Search the code for the question's key terms, read the best match, then answer with citations.",
                           "steps": ["search_code for the key terms", "read_file on the strongest hit", "answer with verified citations"]})

    def _say(self, text):
        for w in re.findall(r"\S+\s*", text):
            if self.delay:
                time.sleep(self.delay)
            yield "delta", w

    def stream(self, messages, tools):
        user_idx = max(i for i, m in enumerate(messages) if m["role"] == "user" and not m["content"].startswith(("[critic]", "[budget]")))
        question = messages[user_idx]["content"]
        tool_msgs = [m for m in messages[user_idx:] if m["role"] == "tool"]
        if not tool_msgs:
            words = [w for w in re.findall(r"[A-Za-z_]{4,}", question) if w.lower() not in {"where", "what", "does", "this", "that", "with", "from", "which", "work", "works"}]
            query = " ".join(words[:6]) or question
            yield from self._say("Let me search the repository for the relevant code.")
            yield "message", {"content": "Let me search the repository for the relevant code.",
                              "tool_calls": [{"id": "demo_1", "name": "search_code", "arguments": json.dumps({"query": query, "k": 6})}]}
            return
        hit = re.search(r"(\S+?):(\d+)-(\d+)", tool_msgs[0]["content"])
        if len(tool_msgs) == 1 and hit:
            path, a, b = hit.group(1), int(hit.group(2)), int(hit.group(3))
            yield from self._say(f"The top result is in {path}; I'll read it before drawing conclusions.")
            yield "message", {"content": f"The top result is in {path}; I'll read it before drawing conclusions.",
                              "tool_calls": [{"id": "demo_2", "name": "read_file", "arguments": json.dumps({"path": path, "start_line": a, "end_line": min(b, a + 60)})}]}
            return
        read = re.search(r"^(\S+) \(lines (\d+)-(\d+)", tool_msgs[-1]["content"])
        if read:
            path, a, b = read.group(1), int(read.group(2)), int(read.group(3))
            text = (f"This is the demo agent (no LLM connected), so it only shows the shape of a real run.\n\n"
                    f"The best match for your question is in `{path}`, lines {a}-{b} [[{path}:{a}-{b}]]. "
                    f"Connect a real model with `PROVIDER_ORDER=gemini,openai,groq` in `backend/.env` for actual analysis.")
        else:
            text = "I could not find anything relevant in this repository for that question."
        yield from self._say(text)
        yield "message", {"content": text, "tool_calls": []}


class FallbackLLM:
    """Priority-ordered providers with per-run stickiness and a shared cooldown for recently failed ones."""

    def __init__(self, backends: list):
        self.backends = backends  # [(ProviderConf, llm)]
        self.failed: set = set()  # names that failed during this run
        self.active = backends[0][0]
        self._switches: list = []

    # ── selection ────────────────────────────────────────────────────────────
    def _cooling(self, name: str) -> bool:
        with _LOCK:
            return _COOLDOWN.get(name, 0) > time.time()

    def _candidates(self) -> list:
        left = [b for b in self.backends if b[0].name not in self.failed]
        fresh = [b for b in left if not self._cooling(b[0].name)]
        return fresh or left  # if everything is cooling, try anyway rather than give up

    def _fail(self, conf: ProviderConf, err: LLMError, errors: list):
        self.failed.add(conf.name)
        errors.append(f"{conf.name}: {str(err)[:200]}")
        secs = COOLDOWN_SECONDS.get(err.kind, 0)
        if secs:
            with _LOCK:
                _COOLDOWN[conf.name] = time.time() + secs
        log.warning("provider %s failed (%s): %s", conf.name, err.kind, err)

    def _notice(self, frm: ProviderConf, to: ProviderConf, err: LLMError) -> dict:
        return {"from": frm.name, "to": to.name, "model": to.label, "kind": err.kind, "reason": str(err)[:180]}

    def _all_failed(self, errors: list) -> LLMError:
        self.failed.clear()  # give the next call a fresh chance
        return LLMError("All AI providers failed. " + " | ".join(errors), "transient")

    # ── API (same shape as OpenAILLM) ────────────────────────────────────────
    def drain_switches(self) -> list:
        out, self._switches = self._switches, []
        return out

    def complete(self, messages, max_tokens=500) -> str:
        errors = []
        while True:
            cands = self._candidates()
            if not cands:
                raise self._all_failed(errors)
            conf, llm = cands[0]
            try:
                text = llm.complete(messages, max_tokens)
                self.active = conf
                return text
            except LLMError as e:
                self._fail(conf, e, errors)
                nxt = self._candidates()
                if nxt:
                    self._switches.append(self._notice(conf, nxt[0][0], e))

    def stream(self, messages, tools):
        errors = []
        while True:
            cands = self._candidates()
            if not cands:
                raise self._all_failed(errors)
            conf, llm = cands[0]
            try:
                for item in llm.stream(messages, tools):
                    yield item
                self.active = conf
                return
            except LLMError as e:
                self._fail(conf, e, errors)
                nxt = self._candidates()
                if nxt:
                    yield "switch", self._notice(conf, nxt[0][0], e)


def make_llm(settings: Settings) -> FallbackLLM:
    active = settings.active_providers
    if not active:
        names = ", ".join(p.name for p in settings.providers)
        raise LLMError(f"No API key configured for any provider ({names}). Set keys in backend/.env, or PROVIDER_ORDER=demo.", "auth")
    attempts = 5 if len(active) == 1 else 2  # with a fallback available, fail over faster
    return FallbackLLM([(p, DemoLLM() if p.name == "demo" else OpenAILLM(p, attempts)) for p in active])
