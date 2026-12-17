"""Evaluate Cairn on a question set.

    python -m evaluation.run_eval --repo /path/to/repo --questions evaluation/medcare.json

Per question it measures (a) a BASELINE, "search once, take the top-k files", which needs no LLM, and
(b) the AGENT: did it open / verifiably cite the expected files, mention the expected terms, and how many
steps, tool calls, critic revisions and provider switches did it need. Writes results.json and report.md.
"""
import argparse
import json
import time
from pathlib import Path

from app.agent.loop import run_agent
from app.config import get_settings
from app.indexer.index import RepoIndex


def _match(expected: str, found) -> bool:
    e = expected.replace("\\", "/").lstrip("./")
    return any(f == e or f.endswith("/" + e) for f in found)


def _frac(expected: list, found) -> float | None:
    return None if not expected else sum(_match(e, found) for e in expected) / len(expected)


def baseline(index, q: dict, k: int = 5) -> dict:
    """Single retrieval pass: no agent, no LLM."""
    paths = []
    for h in index.search(q["question"], k=k * 3):
        if h["path"] not in paths:
            paths.append(h["path"])
    return {"files": paths[:k], "file_recall": _frac(q.get("expect_files", []), paths[:k])}


def score(q: dict, events: list) -> dict:
    expect = q.get("expect_files", [])
    terms = q.get("expect_terms", [])
    error = next((e["message"] for e in events if e["type"] == "error"), "")
    answer = next((e for e in events if e["type"] == "answer"), None)
    text = answer["text"] if answer else ""
    cites = answer["citations"] if answer else []
    seen = {f["path"] for e in events if e["type"] == "tool_result" for f in e.get("files", [])}
    verified = {c["path"] for c in cites if c["status"] == "verified"}
    done = next((e["stats"] for e in events if e["type"] == "done"), {})
    return {
        "answered": answer is not None, "error": error,
        "read_recall": _frac(expect, seen), "cited_recall": _frac(expect, verified),
        "term_recall": (sum(t.lower() in text.lower() for t in terms) / len(terms)) if terms else None,
        "citations": len(cites), "verified_citations": sum(c["status"] == "verified" for c in cites),
        "steps": done.get("steps"), "tool_calls": done.get("tool_calls"), "revisions": done.get("revisions", 0),
        "switches": sum(e["type"] == "provider_switch" for e in events), "ms": done.get("ms"), "model": done.get("model"),
        "answer": text,
    }


def _avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return round(sum(vals) / len(vals), 3) if vals else None


def summarize(results: list) -> dict:
    agent = [r["agent"] for r in results if r["agent"] is not None]
    base = [r["baseline"] for r in results]
    return {
        "questions": len(results),
        "baseline_file_recall": _avg(base, "file_recall"),
        "agent_read_recall": _avg(agent, "read_recall"),
        "agent_cited_recall": _avg(agent, "cited_recall"),
        "agent_term_recall": _avg(agent, "term_recall"),
        "answered": sum(a["answered"] for a in agent) if agent else None,
        "citation_verified_rate": (round(sum(a["verified_citations"] for a in agent) / max(1, sum(a["citations"] for a in agent)), 3) if agent else None),
        "avg_steps": _avg(agent, "steps"), "avg_tool_calls": _avg(agent, "tool_calls"),
        "avg_revisions": _avg(agent, "revisions"), "provider_switches": sum(a["switches"] for a in agent) if agent else None,
        "avg_seconds": round(_avg(agent, "ms") / 1000, 1) if agent and _avg(agent, "ms") else None,
    }


def by_type(results: list) -> dict:
    out = {}
    for t in sorted({r.get("type", "general") for r in results}):
        rows = [r for r in results if r.get("type", "general") == t]
        agent = [r["agent"] for r in rows if r["agent"] is not None]
        out[t] = {"n": len(rows), "baseline": _avg([r["baseline"] for r in rows], "file_recall"),
                  "agent_read": _avg(agent, "read_recall") if agent else None}
    return out


def report(repo: str, summary: dict, results: list) -> str:
    pct = lambda v: "n/a" if v is None else f"{v * 100:.0f}%"
    lines = [f"# Cairn evaluation: {repo}", "", f"{summary['questions']} questions.", "",
             "| Metric | Value |", "|---|---|",
             f"| Baseline: expected files in a single top-5 search | {pct(summary['baseline_file_recall'])} |",
             f"| Agent: expected files opened | {pct(summary['agent_read_recall'])} |",
             f"| Agent: expected files cited and verified | {pct(summary['agent_cited_recall'])} |",
             f"| Agent: expected terms present in answer | {pct(summary['agent_term_recall'])} |",
             f"| Agent: citations that verified | {pct(summary['citation_verified_rate'])} |",
             f"| Agent: avg steps / tool calls / critic revisions | {summary['avg_steps']} / {summary['avg_tool_calls']} / {summary['avg_revisions']} |",
             f"| Agent: provider switches, avg seconds per question | {summary['provider_switches']}, {summary['avg_seconds']} |", "",
             "By question type:", "", "| Type | Questions | Baseline file recall | Agent opened |", "|---|---|---|---|",
             *[f"| {t} | {v['n']} | {pct(v['baseline'])} | {pct(v['agent_read'])} |" for t, v in by_type(results).items()], "",
             "| # | Question | Baseline | Opened | Cited | Terms | Steps | Notes |", "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(results, 1):
        a = r["agent"]
        note = (a["error"][:60] if a and a["error"] else "") if a else ""
        lines.append(f"| {i} | {r['question'][:70]} | {pct(r['baseline']['file_recall'])} | "
                     + (f"{pct(a['read_recall'])} | {pct(a['cited_recall'])} | {pct(a['term_recall'])} | {a['steps']} | {note} |" if a else "- | - | - | - | |"))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", default="evaluation/results")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--k", type=int, default=5, help="baseline top-k files")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between questions (free-tier rate limits)")
    ap.add_argument("--baseline-only", action="store_true", help="skip the agent; no API key needed")
    args = ap.parse_args()

    settings = get_settings()
    qs = json.loads(Path(args.questions).read_text())["questions"]
    if args.limit:
        qs = qs[: args.limit]
    print(f"Indexing {args.repo} ...")
    index = RepoIndex(Path(args.repo), Path(args.repo).name).build(settings.max_repo_mb * 1024 * 1024)
    print(f"  {index.stats['files']} files, {index.stats['chunks']} chunks")
    if not args.baseline_only and not settings.llm_configured:
        raise SystemExit("No provider has an API key. Set keys in backend/.env or use --baseline-only.")

    results = []
    for n, q in enumerate(qs, 1):
        row = {"type": q.get("type", "general"), "question": q["question"], "expect_files": q.get("expect_files", []), "baseline": baseline(index, q, args.k), "agent": None}
        if not args.baseline_only:
            t0 = time.time()
            events = list(run_agent(index, q["question"], [], settings))
            row["agent"] = score(q, events)
            row["agent"]["ms"] = row["agent"]["ms"] or int((time.time() - t0) * 1000)
            time.sleep(args.delay)
        results.append(row)
        a = row["agent"]
        print(f"[{n}/{len(qs)}] baseline={row['baseline']['file_recall']} "
              + (f"opened={a['read_recall']} cited={a['cited_recall']} steps={a['steps']} {a['error'][:60]}" if a else ""))

    summary = summarize(results)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    (out / "report.md").write_text(report(args.repo, summary, results))
    print("\n" + report(args.repo, summary, results))
    print(f"Saved to {out}/results.json and {out}/report.md")


if __name__ == "__main__":
    main()
