"""Agent tools. Each returns a ToolResult: text for the model, a summary for the UI and evidence ranges."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..indexer.index import PathError
from ..indexer.walker import SKIP_DIRS

MAX_TOOL_CHARS = 6000


def _apply_unified_diff(diff: str, work: Path) -> str:
    hunk_re = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    lines = diff.splitlines()
    i = 0
    applied_files = 0
    while i < len(lines):
        if not lines[i].startswith("--- "):
            i += 1
            continue
        old_header = lines[i][4:].strip()
        i += 1
        if i >= len(lines) or not lines[i].startswith("+++ "):
            return "Malformed diff: missing +++ header."
        new_header = lines[i][4:].strip()
        i += 1
        path = new_header.split("\t", 1)[0]
        if path.startswith("b/"):
            path = path[2:]
        elif path.startswith("a/"):
            path = path[2:]
        target = (work / path).resolve()
        if work.resolve() not in target.parents and target != work.resolve():
            return f"Diff contains unsafe path: {path}"
        if not target.is_file():
            return f"Diff targets missing file: {path}"

        hunks = []
        while i < len(lines) and lines[i].startswith("@@"):
            match = hunk_re.match(lines[i])
            if not match:
                return "Malformed diff hunk header."
            old_start = int(match.group(1))
            i += 1
            old_lines = []
            new_lines = []
            while i < len(lines) and not lines[i].startswith("@@") and not lines[i].startswith("--- "):
                line = lines[i]
                if line.startswith("\\"):
                    i += 1
                    continue
                if not line:
                    return "Malformed diff: hunk line is missing a prefix."
                prefix, text = line[0], line[1:]
                if prefix == " ":
                    old_lines.append(text)
                    new_lines.append(text)
                elif prefix == "-":
                    old_lines.append(text)
                elif prefix == "+":
                    new_lines.append(text)
                i += 1
            hunks.append((old_start, old_lines, new_lines))

        text = target.read_text()
        source_lines = text.splitlines()
        newline = "\n"
        for old_start, old_lines, new_lines in reversed(hunks):
            start = old_start - 1
            if source_lines[start:start + len(old_lines)] != old_lines:
                return f"Diff does not apply cleanly to {path}."
            source_lines[start:start + len(old_lines)] = new_lines
        target.write_text(newline.join(source_lines) + (newline if text.endswith(("\n", "\r")) else ""))
        applied_files += 1
    return "" if applied_files else "Malformed diff: no file hunks found."


@dataclass
class ToolResult:
    ok: bool
    text: str
    summary: str
    files: list = field(default_factory=list)  # [{path, start, end}] shown to the model


def _spec(name, description, props, required=()):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": list(required)}}}


def tool_specs(enable_verify: bool) -> list:
    specs = [
        _spec("search_code", "Semantic + keyword search over code chunks (functions, classes, docs). Use for concepts and behaviour.",
              {"query": {"type": "string", "description": "Natural language or identifiers"},
               "k": {"type": "integer", "description": "Results, default 8"},
               "path_prefix": {"type": "string", "description": "Optional directory prefix filter, e.g. src/api"}}, ["query"]),
        _spec("find_symbol", "Find where a function, class or type is defined by name (exact, then fuzzy).",
              {"name": {"type": "string"}}, ["name"]),
        _spec("find_references", "Every line that mentions a symbol (usages, imports, definition).",
              {"symbol": {"type": "string"}}, ["symbol"]),
        _spec("read_file", "Read a file with line numbers. Always read code before describing it. Max ~220 lines per call.",
              {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, ["path"]),
        _spec("list_dir", "List a directory's sub-directories and files.", {"path": {"type": "string", "description": "Relative path; empty for root"}}),
        _spec("file_outline", "List the functions/classes in a file with line ranges.", {"path": {"type": "string"}}, ["path"]),
        _spec("get_call_graph", "Who calls a symbol and/or what it calls (approximate, name-based).",
              {"symbol": {"type": "string"}, "direction": {"type": "string", "enum": ["callers", "callees", "both"]},
               "depth": {"type": "integer", "description": "1-3"}}, ["symbol"]),
        _spec("get_imports", "Files a file imports and files that import it.", {"path": {"type": "string"}}, ["path"]),
    ]
    if enable_verify:
        specs.append(_spec("verify_patch", "Apply a unified diff to a temporary copy of the repo and run its test command.",
                           {"diff": {"type": "string", "description": "Unified diff with a/ and b/ paths"}}, ["diff"]))
    return specs


def _clip(text: str) -> str:
    return text if len(text) <= MAX_TOOL_CHARS else text[:MAX_TOOL_CHARS] + f"\n… [truncated, {len(text) - MAX_TOOL_CHARS} more characters]"


class ToolBox:
    def __init__(self, index, settings):
        self.index = index
        self.settings = settings
        self.evidence: dict = {}  # path -> [(start, end)]
        self.seen_calls: set = set()

    # called by the loop
    def run(self, name: str, args: dict) -> ToolResult:
        key = (name, json.dumps(args, sort_keys=True))
        if key in self.seen_calls:
            return ToolResult(False, "You already made this exact call. Use a different tool or different arguments, or answer now.",
                              "Repeated call skipped")
        self.seen_calls.add(key)
        fn = getattr(self, f"_t_{name}", None)
        if fn is None:
            return ToolResult(False, f"Unknown tool: {name}", f"Unknown tool {name}")
        try:
            res = fn(**args)
        except PathError as e:
            return ToolResult(False, str(e), str(e))
        except TypeError as e:
            return ToolResult(False, f"Bad arguments for {name}: {e}", "Bad arguments")
        for f in res.files:
            self.evidence.setdefault(f["path"], []).append((f["start"], f["end"]))
        res.text = _clip(res.text)
        return res

    # ── tools ────────────────────────────────────────────────────────────────
    def _t_search_code(self, query: str, k: int = 8, path_prefix: str = ""):
        hits = self.index.search(query, k=max(1, min(int(k), 15)), path_prefix=path_prefix)
        if not hits:
            return ToolResult(True, "No matches. Try different keywords or identifiers.", "0 matches")
        out = []
        for i, h in enumerate(hits, 1):
            out.append(f"{i}. {h['path']}:{h['start']}-{h['end']}  [{h['kind']}] {h['name']}  (score {h['score']})\n{h['snippet']}")
        files = [{"path": h["path"], "start": h["snippet_start"], "end": h["snippet_end"]} for h in hits]
        return ToolResult(True, "\n\n".join(out), f"{len(hits)} matches · top: {hits[0]['path']}", files)

    def _t_find_symbol(self, name: str):
        defs = self.index.find_symbol(name)
        if not defs:
            return ToolResult(True, f"No symbol named '{name}'. Try search_code.", "not found")
        text = "\n".join(f"{d['path']}:{d['start']}-{d['end']}  [{d['kind']}] {d['name']}\n      {d['signature']}" for d in defs)
        return ToolResult(True, text, f"{len(defs)} definition(s) · {defs[0]['path']}",
                          [{"path": d["path"], "start": d["start"], "end": d["start"]} for d in defs])

    def _t_find_references(self, symbol: str):
        refs = self.index.find_references(symbol)
        if not refs:
            return ToolResult(True, f"No references to '{symbol}'.", "0 references")
        text = "\n".join(f"{r['path']}:{r['line']}{' (definition)' if r['is_definition'] else ''}  {r['text']}" for r in refs)
        n_files = len({r["path"] for r in refs})
        return ToolResult(True, text, f"{len(refs)} references in {n_files} file(s)",
                          [{"path": r["path"], "start": r["line"], "end": r["line"]} for r in refs])

    def _t_read_file(self, path: str, start_line: int = 1, end_line: int = 0):
        r = self.index.read_file(path, start_line, end_line)
        body = "\n".join(f"{r['start'] + i:>5}| {ln}" for i, ln in enumerate(r["lines"]))
        head = f"{r['path']} (lines {r['start']}-{r['end']} of {r['total_lines']})"
        more = f"\n[file continues: call read_file with start_line={r['end'] + 1}]" if r["end"] < r["total_lines"] else ""
        return ToolResult(True, f"{head}\n{body}{more}", f"{r['end'] - r['start'] + 1} lines of {r['total_lines']}",
                          [{"path": r["path"], "start": r["start"], "end": r["end"]}])

    def _t_list_dir(self, path: str = ""):
        d = self.index.list_dir(path)
        lines = [f"{x['name']}/  ({x['files']} files)" for x in d["dirs"]] + [f"{x['name']}  ({x['lines']} lines)" for x in d["files"]]
        return ToolResult(True, f"{d['path']}\n" + "\n".join(lines), f"{len(d['dirs'])} dirs, {len(d['files'])} files")

    def _t_file_outline(self, path: str):
        items = self.index.outline(path)
        if not items:
            return ToolResult(True, "No symbols found in this file; use read_file.", "no symbols")
        text = "\n".join(f"{i['start']}-{i['end']}  [{i['kind']}] {i['name']}" for i in items)
        return ToolResult(True, text, f"{len(items)} symbols in {path}",
                          [{"path": self.index._clean(path), "start": i["start"], "end": i["start"]} for i in items])

    def _t_get_call_graph(self, symbol: str, direction: str = "both", depth: int = 1):
        g = self.index.call_graph(symbol, direction, int(depth))
        parts = []
        for key in ("callers", "callees"):
            if key in g:
                lv = g[key]
                parts.append(f"{key}:\n" + ("\n".join(f"  depth {i + 1}: {', '.join(l)}" for i, l in enumerate(lv)) if lv else "  (none)"))
        n = sum(len(l) for key in ("callers", "callees") for l in g.get(key, []))
        return ToolResult(True, f"{symbol}\n" + "\n".join(parts) + "\n(approximate: matched by name)", f"{n} related symbols")

    def _t_get_imports(self, path: str):
        g = self.index.imports_of(path)
        text = f"{g['path']}\nimports:\n  " + ("\n  ".join(g["imports"]) or "(none resolved)") + \
               "\nimported by:\n  " + ("\n  ".join(g["imported_by"]) or "(none)")
        return ToolResult(True, text, f"{len(g['imports'])} imports · {len(g['imported_by'])} importers")

    def _t_verify_patch(self, diff: str):
        if not self.settings.enable_patch_verify:
            return ToolResult(False, "Patch verification is disabled.", "disabled")
        with tempfile.TemporaryDirectory(prefix="cairn-verify-") as tmp:
            work = Path(tmp) / "repo"
            shutil.copytree(self.index.root, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
            apply_error = _apply_unified_diff(diff, work)
            if apply_error:
                return ToolResult(False, f"Patch did not apply:\n{apply_error}", "patch failed to apply")
            try:
                command = self.settings.test_command
                if os.name == "nt":
                    command = re.sub(r"(?i)^python3(?=\s|$)", lambda _: f'"{sys.executable}"', command)
                run = subprocess.run(command, cwd=work, shell=True, capture_output=True, text=True,
                                     timeout=self.settings.test_timeout)
            except subprocess.TimeoutExpired:
                return ToolResult(False, f"Tests timed out after {self.settings.test_timeout}s.", "tests timed out")
            tail = (run.stdout + run.stderr)[-2500:]
            ok = run.returncode == 0
            return ToolResult(ok, f"Patch applied. `{self.settings.test_command}` exited {run.returncode}.\n{tail}",
                              "patch applied · tests passed" if ok else f"patch applied · tests failed (exit {run.returncode})")
