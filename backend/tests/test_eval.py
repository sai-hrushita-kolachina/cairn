from evaluation.run_eval import baseline, report, score, summarize


def test_baseline_uses_one_search_and_suffix_matching(index):
    q = {"question": "validate credentials and return a session token", "expect_files": ["auth.py"]}
    assert baseline(index, q)["file_recall"] == 1.0  # 'auth.py' matches 'api/auth.py'
    assert baseline(index, {"question": "price", "expect_files": ["api/db.py"]}, k=1)["file_recall"] == 0.0


def test_score_reads_events():
    q = {"question": "x", "expect_files": ["api/auth.py", "api/db.py"], "expect_terms": ["token", "hash"]}
    events = [
        {"type": "tool_result", "files": [{"path": "api/auth.py", "start": 1, "end": 9}]},
        {"type": "tool_result", "files": [{"path": "api/db.py", "start": 1, "end": 2}]},
        {"type": "provider_switch"},
        {"type": "answer", "text": "It creates a TOKEN.", "citations": [
            {"path": "api/auth.py", "status": "verified"}, {"path": "api/ghost.py", "status": "invalid"}]},
        {"type": "done", "stats": {"steps": 3, "tool_calls": 2, "revisions": 1, "ms": 4200, "model": "groq · m"}},
    ]
    s = score(q, events)
    assert s["read_recall"] == 1.0 and s["cited_recall"] == 0.5 and s["term_recall"] == 0.5
    assert (s["citations"], s["verified_citations"], s["switches"], s["revisions"]) == (2, 1, 1, 1)


def test_score_handles_errors_and_summary_and_report(index):
    q = {"question": "x", "expect_files": ["api/auth.py"]}
    bad = score(q, [{"type": "error", "message": "All AI providers failed"}])
    assert not bad["answered"] and bad["read_recall"] == 0.0 and "failed" in bad["error"]
    rows = [{"question": "x", "expect_files": [], "baseline": {"file_recall": 0.5}, "agent": bad}]
    s = summarize(rows)
    assert s["questions"] == 1 and s["baseline_file_recall"] == 0.5
    assert "Cairn evaluation" in report("demo", s, rows)
