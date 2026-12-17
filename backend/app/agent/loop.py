"""The agent loop: plan -> (think, call tools, observe) -> draft -> critic -> answer """
import json
import logging
import re
import time

from . import prompts
from .critic import issues, verify_citations
from .llm import LLMError, make_llm
from .tools import ToolBox, tool_specs

log = logging.getLogger("cairn.agent")


def _parse_plan(raw: str):
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        steps = [str(s) for s in data.get("steps", [])][:6]
        return {"approach": str(data.get("approach", "")), "steps": steps} if steps or data.get("approach") else None
    except (json.JSONDecodeError, AttributeError):
        return None


def run_agent(index, question: str, history: list, settings, llm=None):
    t0 = time.time()
    try:
        llm = llm or make_llm(settings)
    except LLMError as e:
        yield {"type": "error", "message": str(e)}
        return

    box = ToolBox(index, settings)
    specs = tool_specs(settings.enable_patch_verify)
    system = prompts.SYSTEM.format(verify_note=prompts.VERIFY_NOTE if settings.enable_patch_verify else "")
    system += "\n\n" + index.overview()
    messages = [{"role": "system", "content": system}]
    for h in history[-8:]:
        if h.get("role") in {"user", "assistant"} and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"][:4000]})
    messages.append({"role": "user", "content": question})

    chain = [p.name for p in settings.active_providers]
    yield {"type": "start", "max_steps": settings.max_steps, "provider": settings.provider, "model": settings.model, "chain": chain}

    # 1) plan (best effort; never blocks the run)
    try:
        raw = llm.complete([{"role": "system", "content": prompts.PLAN + index.overview()},
                            {"role": "user", "content": question}], max_tokens=400)
        for sw in getattr(llm, "drain_switches", lambda: [])():
            yield {"type": "provider_switch", **sw}
        plan = _parse_plan(raw)
        if plan:
            yield {"type": "plan", **plan}
    except Exception:  # noqa: BLE001 - planning is optional (LLMError included); the main loop reports real failures
        log.exception("planning failed")

    # 2) act / observe loop
    step = revisions = n_tools = 0
    forced = False
    try:
        while True:
            step += 1
            final_turn = step > settings.max_steps
            if final_turn and not forced:
                forced = True
                messages.append({"role": "user", "content": prompts.FORCE_FINAL})
            yield {"type": "turn", "step": min(step, settings.max_steps), "final": final_turn}

            msg = None
            for kind, payload in llm.stream(messages, None if final_turn else specs):
                if kind == "delta":
                    yield {"type": "delta", "text": payload}
                elif kind == "switch":  # provider failed; the next one restarts this turn
                    yield {"type": "provider_switch", **payload}
                else:
                    msg = payload
            content = (msg or {}).get("content", "") or ""
            calls = [] if final_turn else (msg or {}).get("tool_calls", [])

            if calls:
                if content.strip():
                    yield {"type": "thought", "step": step, "text": content.strip()}
                sent_calls = []
                for c in calls:
                    call = {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
                    if c.get("extra_content"):  # keep provider extras (Gemini thought signatures) verbatim
                        call["extra_content"] = c["extra_content"]
                    sent_calls.append(call)
                messages.append({"role": "assistant", "content": content or None, "tool_calls": sent_calls})
                for c in calls:
                    try:
                        args = json.loads(c["arguments"] or "{}")
                        if not isinstance(args, dict):
                            raise ValueError("arguments must be an object")
                    except (json.JSONDecodeError, ValueError):
                        args = None
                    yield {"type": "tool_call", "id": c["id"], "name": c["name"], "args": args or {}, "step": step}
                    t1 = time.time()
                    if args is None:
                        from .tools import ToolResult
                        res = ToolResult(False, "Arguments were not valid JSON. Retry with a JSON object.", "invalid arguments")
                    else:
                        res = box.run(c["name"], args)
                    n_tools += 1
                    yield {"type": "tool_result", "id": c["id"], "name": c["name"], "ok": res.ok, "summary": res.summary,
                           "output": res.text[:3500], "ms": int((time.time() - t1) * 1000), "files": res.files[:12]}
                    messages.append({"role": "tool", "tool_call_id": c["id"], "content": res.text})
                continue

            if not content.strip():
                if forced:
                    yield {"type": "error", "message": "The model returned an empty answer."}
                    return
                messages.append({"role": "user", "content": "Please continue: call a tool or write your final answer."})
                continue

            cites = verify_citations(index, content, box.evidence)
            problems = issues(cites)
            if problems and revisions < settings.max_revisions and not final_turn:
                revisions += 1
                yield {"type": "critic", "ok": False, "citations": cites, "issues": problems, "revision": revisions}
                yield {"type": "draft_rejected"}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": prompts.REVISE.format(problems="\n".join(f"- {p}" for p in problems))})
                continue

            yield {"type": "critic", "ok": not problems, "citations": cites, "issues": problems, "revision": revisions}
            yield {"type": "answer", "text": content, "citations": cites}
            yield {"type": "done", "stats": {"steps": min(step, settings.max_steps), "tool_calls": n_tools, "revisions": revisions,
                                             "files_seen": len(box.evidence), "ms": int((time.time() - t0) * 1000),
                                             "model": getattr(getattr(llm, "active", None), "label", None)}}
            return
    except LLMError as e:
        yield {"type": "error", "message": str(e)}
    except GeneratorExit:
        raise
    except Exception as e:  # noqa: BLE001
        log.exception("agent failed")
        yield {"type": "error", "message": f"Agent error: {e.__class__.__name__}: {e}"}
