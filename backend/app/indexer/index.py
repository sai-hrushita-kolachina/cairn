"""RepoIndex: chunks + symbol table + reference search + call/import graphs for one repository."""
import re
import time
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from .bm25 import BM25, tokenize
from .chunker import chunk_file
from .walker import iter_files, language_for

_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_PY_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", re.M)
_JS_IMPORT = re.compile(r"""(?:import\s+(?:[^'";]*?\s+from\s+)?|require\(\s*|import\(\s*)['"]([^'"]+)['"]""")
RRF_K = 60


class PathError(ValueError):
    pass


class RepoIndex:
    def __init__(self, root: Path, name: str):
        self.root = Path(root).resolve()
        self.name = name
        self.files: dict = {}  # path -> lines
        self.langs: dict = {}  # path -> language
        self.chunks: list = []
        self.symbols: dict = defaultdict(list)  # name -> [chunk]
        self.stats: dict = {}
        self._bm25 = None
        self._embedder = None
        self._callers: dict = defaultdict(set)
        self._imports: dict = {}
        self._imported_by: dict = defaultdict(set)

    # ── build ────────────────────────────────────────────────────────────────
    def build(self, max_bytes: int, progress=None):
        t0 = time.time()
        for rel, text in iter_files(self.root, max_bytes):
            self.files[rel] = text.splitlines()
            self.langs[rel] = language_for(rel)
            self.chunks.extend(chunk_file(rel, self.langs[rel], text, len(self.chunks)))
            if progress and len(self.files) % 25 == 0:
                progress(len(self.files))
        for c in self.chunks:
            if c.name and c.kind != "module":
                self.symbols[c.name].append(c)
        self._build_bm25()
        self._build_call_graph()
        self._build_import_graph()
        lang_lines = Counter()
        for p, ls in self.files.items():
            lang_lines[self.langs[p]] += len(ls)
        self.stats = {
            "files": len(self.files),
            "chunks": len(self.chunks),
            "symbols": sum(len(v) for v in self.symbols.values()),
            "lines": sum(len(v) for v in self.files.values()),
            "languages": [{"name": k, "lines": v} for k, v in lang_lines.most_common(6)],
            "retrieval": "BM25",
            "build_seconds": round(time.time() - t0, 2),
        }
        return self

    @staticmethod
    def _embed_text(c) -> str:
        return f"{c.path}\n{c.qualname or c.name}\n{c.text[:1500]}"

    def _build_bm25(self):
        docs = []
        for c in self.chunks:
            toks = tokenize(c.text)
            toks += tokenize(c.path) * 2 + tokenize(c.qualname or c.name) * 3
            docs.append(toks)
        self._bm25 = BM25(docs)

    def _build_call_graph(self):
        names = set(self.symbols)
        for c in self.chunks:
            if not c.name or c.kind in {"module", "doc", "block"}:
                continue
            callees = c.calls if c.lang == "python" and c.calls else set(_IDENT.findall(c.text))
            for callee in (callees & names) - {c.name}:
                self._callers[callee].add(c.qualname or c.name)

    def _build_import_graph(self):
        py_mods = {}
        for p in self.files:
            if p.endswith(".py"):
                mod = p[:-3].replace("/", ".")
                py_mods[mod] = p
                if mod.endswith(".__init__"):
                    py_mods[mod[: -len(".__init__")]] = p
        for p, lines in self.files.items():
            src = "\n".join(lines)
            found = set()
            if p.endswith(".py"):
                for m in _PY_IMPORT.finditer(src):
                    for mod in ([m.group(1)] if m.group(1) else [s.strip().split(" as ")[0] for s in m.group(2).split(",")]):
                        if mod.startswith("."):  # relative import: resolve against this file's package
                            level = len(mod) - len(mod.lstrip("."))
                            pkg = p.split("/")[:-1]
                            pkg = pkg[: len(pkg) - (level - 1)] if level > 1 else pkg
                            rest = mod.lstrip(".")
                            mod = ".".join(pkg + ([rest] if rest else []))
                            if not mod:
                                continue
                        for cand in (mod, *[mod.rsplit(".", i)[0] for i in range(1, mod.count(".") + 1)]):
                            hit = next((v for k, v in py_mods.items() if k == cand or k.endswith("." + cand)), None)
                            if hit and hit != p:
                                found.add(hit)
                                break
            elif self.langs[p] in {"javascript", "typescript"}:
                for m in _JS_IMPORT.finditer(src):
                    spec = m.group(1)
                    if not spec.startswith("."):
                        continue
                    base = PurePosixPath(p).parent / spec
                    norm = PurePosixPath(*[x for x in self._norm_parts(base)])
                    for ext in ("", ".js", ".jsx", ".ts", ".tsx", ".mjs", "/index.js", "/index.ts", "/index.tsx", "/index.jsx"):
                        cand = str(norm) + ext
                        if cand in self.files:
                            found.add(cand)
                            break
            self._imports[p] = sorted(found)
            for f in found:
                self._imported_by[f].add(p)

    @staticmethod
    def _norm_parts(path):
        out = []
        for part in path.parts:
            if part == "..":
                if out:
                    out.pop()
            elif part != ".":
                out.append(part)
        return out

    # ── retrieval ────────────────────────────────────────────────────────────
    def search(self, query: str, k: int = 8, path_prefix: str = "", lang: str = "") -> list:
        toks = tokenize(query)
        if not toks:
            return []
        bm = self._bm25.scores(toks)
        ranked = sorted(bm.items(), key=lambda x: -x[1])[: k * 6]
        fused = {i: 1.0 / (RRF_K + r) for r, (i, _) in enumerate(ranked)}
        if self._embedder:
            for r, (i, _) in enumerate(self._embedder.query(query, k * 6)):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + r)
        out = []
        for i, score in sorted(fused.items(), key=lambda x: -x[1]):
            c = self.chunks[i]
            if path_prefix and not c.path.startswith(path_prefix):
                continue
            if lang and c.lang != lang.lower():
                continue
            out.append({"path": c.path, "start": c.start, "end": c.end, "kind": c.kind,
                        "name": c.qualname or c.name, "score": round(score * 100, 2), **self._snippet(c, toks)})
            if len(out) >= k:
                break
        return out

    @staticmethod
    def _snippet(c, toks, max_lines: int = 6) -> dict:
        lines = c.text.splitlines()
        tokset = set(toks)
        best, best_i = -1, 0
        for i, ln in enumerate(lines):
            s = len(tokset & set(tokenize(ln)))
            if s > best:
                best, best_i = s, i
        a = max(0, min(best_i - 1, len(lines) - max_lines))
        shown = lines[a:a + max_lines]
        return {"snippet": "\n".join(f"{c.start + a + j:>5}  {ln[:160]}" for j, ln in enumerate(shown)),
                "snippet_start": c.start + a, "snippet_end": c.start + a + len(shown) - 1}

    def find_symbol(self, name: str, kind: str = "") -> list:
        name = name.strip()
        short = name.split(".")[-1]
        hits = list(self.symbols.get(short, []))
        if "." in name:
            hits = [c for c in hits if c.qualname.endswith(name)] or hits
        if not hits:  # case-insensitive / substring fallback
            low = short.lower()
            for n, cs in self.symbols.items():
                if low == n.lower() or (len(low) > 3 and low in n.lower()):
                    hits.extend(cs)
        if kind:
            hits = [c for c in hits if c.kind == kind]
        seen, out = set(), []
        for c in hits:
            if (c.path, c.start) in seen:
                continue
            seen.add((c.path, c.start))
            first = c.text.splitlines()[0].strip()[:140]
            out.append({"path": c.path, "start": c.start, "end": c.end, "kind": c.kind,
                        "name": c.qualname or c.name, "signature": first})
        return out[:20]

    def find_references(self, symbol: str, limit: int = 40) -> list:
        rx = re.compile(rf"(?<![\w$]){re.escape(symbol.split('.')[-1])}(?![\w$])")
        defs = {(c.path, c.start) for c in self.symbols.get(symbol.split(".")[-1], [])}
        out = []
        for path, lines in self.files.items():
            if self.langs[path] in {"markdown", "plaintext", "json"}:
                continue
            for i, ln in enumerate(lines, 1):
                if rx.search(ln):
                    out.append({"path": path, "line": i, "text": ln.strip()[:160], "is_definition": (path, i) in defs})
                    if len(out) >= limit:
                        return out
        return out

    def call_graph(self, symbol: str, direction: str = "both", depth: int = 1) -> dict:
        depth = max(1, min(depth, 3))
        short = symbol.split(".")[-1]
        result = {"symbol": symbol}
        if direction in {"callers", "both"}:
            result["callers"] = self._walk(short, depth, self._callers_of)
        if direction in {"callees", "both"}:
            result["callees"] = self._walk(short, depth, self._callees_of)
        return result

    def _callers_of(self, name):
        return sorted({q.split(".")[-1] for q in self._callers.get(name, set())})

    def _callees_of(self, name):
        out = set()
        for c in self.symbols.get(name, []):
            callees = c.calls if c.lang == "python" and c.calls else set(_IDENT.findall(c.text))
            out |= (callees & set(self.symbols)) - {name}
        return sorted(out)

    def _walk(self, start, depth, step):
        levels, seen, frontier = [], {start}, [start]
        for _ in range(depth):
            nxt = []
            for n in frontier:
                for m in step(n):
                    if m not in seen:
                        seen.add(m)
                        nxt.append(m)
            if not nxt:
                break
            levels.append(sorted(nxt)[:25])
            frontier = nxt
        return levels

    def imports_of(self, path: str) -> dict:
        path = self._clean(path)
        return {"path": path, "imports": self._imports.get(path, []), "imported_by": sorted(self._imported_by.get(path, []))[:30]}

    # ── file access ──────────────────────────────────────────────────────────
    def _clean(self, path: str) -> str:
        p = PurePosixPath(path.replace("\\", "/").lstrip("/"))
        if ".." in p.parts:
            raise PathError("Path must stay inside the repository.")
        return str(p) if str(p) != "." else ""

    def read_file(self, path: str, start: int = 1, end: int = 0, max_lines: int = 220) -> dict:
        path = self._clean(path)
        if path not in self.files:
            close = [p for p in self.files if p.endswith("/" + path) or p.endswith(path)][:5]
            raise PathError(f"File not found: {path}." + (f" Did you mean: {', '.join(close)}?" if close else ""))
        lines = self.files[path]
        total = len(lines)
        start = max(1, int(start or 1))
        end = int(end or 0) or min(total, start + max_lines - 1)
        end = min(end, total, start + max_lines - 1)
        return {"path": path, "start": start, "end": end, "total_lines": total, "language": self.langs[path],
                "lines": lines[start - 1:end]}

    def list_dir(self, path: str = "") -> dict:
        path = self._clean(path)
        prefix = path + "/" if path else ""
        dirs, files = Counter(), []
        for p in self.files:
            if not p.startswith(prefix):
                continue
            rest = p[len(prefix):]
            if "/" in rest:
                dirs[rest.split("/")[0]] += 1
            else:
                files.append({"name": rest, "lines": len(self.files[p])})
        if not dirs and not files:
            raise PathError(f"Directory not found or empty: {path or '.'}")
        return {"path": path or ".", "dirs": [{"name": d, "files": n} for d, n in sorted(dirs.items())], "files": files}

    def outline(self, path: str) -> list:
        path = self._clean(path)
        if path not in self.files:
            raise PathError(f"File not found: {path}")
        return [{"name": c.qualname or c.name, "kind": c.kind, "start": c.start, "end": c.end}
                for c in self.chunks if c.path == path and c.name and c.kind != "module"]

    def tree(self) -> dict:
        root: dict = {}
        for p in sorted(self.files):
            node = root
            parts = p.split("/")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = None
        def conv(d, prefix=""):
            items = []
            for name, sub in sorted(d.items(), key=lambda kv: (kv[1] is None, kv[0].lower())):
                full = prefix + name
                items.append({"name": name, "path": full, "type": "file"} if sub is None
                             else {"name": name, "path": full, "type": "dir", "children": conv(sub, full + "/")})
            return items
        return {"name": self.name, "children": conv(root)}

    def overview(self, max_entries: int = 40) -> str:
        top = self.list_dir("")
        parts = [f"{d['name']}/ ({d['files']} files)" for d in top["dirs"][:max_entries]]
        parts += [f["name"] for f in top["files"][:max_entries]]
        langs = ", ".join(f"{l['name']} {l['lines']}" for l in self.stats.get("languages", []))
        return (f"Repository: {self.name}\nFiles: {self.stats.get('files')}  Lines: {self.stats.get('lines')}  "
                f"Languages (lines): {langs}\nTop level: {'; '.join(parts)}")
