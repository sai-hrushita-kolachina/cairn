import json

from app.agent.critic import verify_citations
from app.agent.loop import run_agent
from app.agent.tools import ToolBox
from app.config import get_settings


class ScriptedLLM:
    """Replays scripted model turns: each is (content, [tool calls]) ."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.seen = []

    def complete(self, messages, max_tokens=500):
        return '{"approach": "look at auth", "steps": ["search", "read"]}'

    def stream(self, messages, tools):
        self.seen.append(messages[-1])
        content, calls = self.turns.pop(0)
        for w in content.split(" "):
            yield "delta", w + " "
        yield "message", {"content": content, "tool_calls": [
            {"id": f"c{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(calls)]}


def run(index, llm):
    return list(run_agent(index, "how does login work?", [], get_settings(), llm))


def types(events):
    return [e["type"] for e in events]


def test_happy_path_with_verified_citations(index):
    llm = ScriptedLLM([
        ("Searching.", [("search_code", {"query": "login session token"})]),
        ("", [("read_file", {"path": "api/auth.py", "start_line": 9, "end_line": 15})]),
        ("login checks the hash [[api/auth.py:9-15]].", []),
    ])
    ev = run(index, llm)
    assert types(ev)[0] == "start" and "plan" in types(ev)
    assert types(ev).count("tool_call") == 2 and "thought" in types(ev)
    answer = next(e for e in ev if e["type"] == "answer")
    assert answer["citations"][0]["status"] == "verified"
    assert ev[-1]["type"] == "done" and ev[-1]["stats"]["tool_calls"] == 2


def test_critic_rejects_invented_citation_then_accepts_fix(index):
    llm = ScriptedLLM([
        ("It lives in [[api/auth.py:900-950]] and [[api/ghost.py:1]].", []),
        ("", [("read_file", {"path": "api/auth.py", "start_line": 9, "end_line": 15})]),
        ("Fixed: [[api/auth.py:9-15]].", []),
    ])
    ev = run(index, llm)
    t = types(ev)
    assert "draft_rejected" in t
    crit = [e for e in ev if e["type"] == "critic"]
    assert not crit[0]["ok"] and len(crit[0]["issues"]) == 2
    assert crit[-1]["ok"] and next(e for e in ev if e["type"] == "answer")["text"].startswith("Fixed")
    assert "[critic]" in llm.seen[1]["content"]


def test_uninspected_citation_is_flagged(index):
    box = ToolBox(index, get_settings())
    res = verify_citations(index, "see [[api/db.py:1-3]]", box.evidence)
    assert res[0]["status"] == "uninspected"
    box.run("read_file", {"path": "api/db.py"})
    assert verify_citations(index, "see [[api/db.py:1-3]]", box.evidence)[0]["status"] == "verified"


def test_duplicate_tool_calls_are_blocked(index):
    box = ToolBox(index, get_settings())
    assert box.run("find_symbol", {"name": "login"}).ok
    assert not box.run("find_symbol", {"name": "login"}).ok


def test_step_budget_forces_final_answer(index):
    s = get_settings()
    calls = [("", [("list_dir", {"path": p})]) for p in ["", "api", "web"]]
    llm = ScriptedLLM(calls[:2] + [("Best effort answer, nothing verified.", [])])
    import dataclasses
    small = dataclasses.replace(s, max_steps=2)
    ev = list(run_agent(index, "q", [], small, llm))
    assert next(e for e in ev if e["type"] == "turn" and e["final"])
    assert ev[-1]["type"] == "done"


def test_bad_tool_arguments_do_not_crash(index):
    llm = ScriptedLLM([("", [("read_file", {"wrong": 1})]), ("Could not read.", [])])
    ev = run(index, llm)
    res = next(e for e in ev if e["type"] == "tool_result")
    assert not res["ok"] and ev[-1]["type"] == "done"


def test_verify_patch_applies_and_runs_tests(tmp_path):
    import dataclasses
    from app.indexer.index import RepoIndex

    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    idx = RepoIndex(tmp_path, "calc").build(10_000_000)
    s = dataclasses.replace(get_settings(), enable_patch_verify=True,
                            test_command='python3 -c "import calc; assert calc.add(1, 1) == 2"', test_timeout=30)
    box = ToolBox(idx, s)
    bad = "--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n-    return a - b\n+    return a * b\n"
    good = bad.replace("a * b", "a + b")
    r1 = box.run("verify_patch", {"diff": bad})
    assert not r1.ok and "tests failed" in r1.summary
    r2 = box.run("verify_patch", {"diff": good})
    assert r2.ok and "tests passed" in r2.summary
    assert "a - b" in (tmp_path / "calc.py").read_text()  # original repo untouched
    assert not ToolBox(idx, get_settings()).run("verify_patch", {"diff": good}).ok  # disabled by default


def test_provider_extras_are_echoed_back_to_the_model(index):
    """Gemini 3.x needs extra_content.google.thought_signature returned with each tool call."""
    sig = {"google": {"thought_signature": "abc123"}}

    class SigLLM(ScriptedLLM):
        def stream(self, messages, tools):
            self.seen.append(messages)
            content, calls = self.turns.pop(0)
            yield "message", {"content": content, "tool_calls": [
                {"id": "c0", "name": n, "arguments": json.dumps(a), "extra_content": sig} for n, a in calls]}

    llm = SigLLM([("", [("list_dir", {"path": ""})]), ("Done.", [])])
    run(index, llm)
    assistant = [m for m in llm.seen[1] if m["role"] == "assistant"][0]
    assert assistant["tool_calls"][0]["extra_content"] == sig


def test_plan_failure_does_not_abort_run(index):
    from app.agent.llm import LLMError

    class FlakyPlan(ScriptedLLM):
        def complete(self, messages, max_tokens=500):
            raise LLMError("overloaded")

    ev = run(index, FlakyPlan([("Answer without a plan.", [])]))
    assert "plan" not in types(ev) and ev[-1]["type"] == "done"
