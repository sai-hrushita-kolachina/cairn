"""Symbol-aware chunking.
Chunks align with functions/classes so retrieval returns whole units.
"""
import ast
import re
from dataclasses import dataclass, field

MAX_CHUNK_LINES = 120
WINDOW = 80
OVERLAP = 10


@dataclass
class Chunk:
    id: int
    path: str
    start: int  
    end: int
    kind: str  
    name: str 
    qualname: str
    lang: str
    text: str
    calls: set = field(default_factory=set)


# kind, regex with a named group `name`
JS = [
    ("class", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(?P<name>[A-Za-z_$][\w$]*)")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?function")),
    ("type", re.compile(r"^\s*(?:export\s+)?(?:interface|type|enum)\s+(?P<name>[A-Za-z_$][\w$]*)")),
]
PATTERNS = {
    "javascript": JS,
    "typescript": JS,
    "go": [
        ("function", re.compile(r"^func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*[\[(]")),
        ("type", re.compile(r"^type\s+(?P<name>[A-Za-z_]\w*)\s+(?:struct|interface)")),
    ],
    "rust": [
        ("function", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+(?P<name>[A-Za-z_]\w*)")),
        ("type", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+(?P<name>[A-Za-z_]\w*)")),
        ("class", re.compile(r"^\s*impl(?:<[^>]*>)?\s+(?:[\w:<>]+\s+for\s+)?(?P<name>[A-Za-z_]\w*)")),
    ],
    "java": [
        ("class", re.compile(r"^\s*(?:(?:public|private|protected|abstract|final|static|sealed)\s+)*(?:class|interface|enum|record)\s+(?P<name>[A-Za-z_]\w*)")),
        ("method", re.compile(r"^\s*(?:(?:public|private|protected|static|final|abstract|synchronized|override)\s+)+[\w<>\[\],.? ]+\s+(?P<name>[A-Za-z_]\w*)\s*\([^;]*$")),
    ],
    "kotlin": [
        ("class", re.compile(r"^\s*(?:(?:data|sealed|open|abstract|enum)\s+)*(?:class|interface|object)\s+(?P<name>[A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:(?:private|public|internal|override|suspend|inline)\s+)*fun\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?(?P<name>[A-Za-z_]\w*)")),
    ],
    "csharp": [
        ("class", re.compile(r"^\s*(?:(?:public|private|protected|internal|static|abstract|sealed|partial)\s+)*(?:class|interface|struct|enum|record)\s+(?P<name>[A-Za-z_]\w*)")),
        ("method", re.compile(r"^\s*(?:(?:public|private|protected|internal|static|virtual|override|async|abstract)\s+)+[\w<>\[\],.? ]+\s+(?P<name>[A-Za-z_]\w*)\s*\([^;]*$")),
    ],
    "ruby": [
        ("class", re.compile(r"^\s*(?:class|module)\s+(?P<name>[A-Z]\w*)")),
        ("function", re.compile(r"^\s*def\s+(?:self\.)?(?P<name>[A-Za-z_]\w*[?!=]?)")),
    ],
    "php": [
        ("class", re.compile(r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait)\s+(?P<name>[A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:(?:public|private|protected|static)\s+)*function\s+&?(?P<name>[A-Za-z_]\w*)")),
    ],
    "swift": [
        ("class", re.compile(r"^\s*(?:(?:public|private|open|final)\s+)*(?:class|struct|enum|protocol|extension)\s+(?P<name>[A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:(?:public|private|static|override|mutating)\s+)*func\s+(?P<name>[A-Za-z_]\w*)")),
    ],
    "scala": [
        ("class", re.compile(r"^\s*(?:case\s+)?(?:class|object|trait)\s+(?P<name>[A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:override\s+)?def\s+(?P<name>[A-Za-z_]\w*)")),
    ],
    "bash": [("function", re.compile(r"^\s*(?:function\s+)?(?P<name>[A-Za-z_][\w-]*)\s*\(\)\s*\{?"))],
}


def _windows(path, lang, lines, offset, kind, name, qual, next_id):
    """Split a line range into <= MAX_CHUNK_LINES pieces (overlapping when generic)."""
    out = []
    n = len(lines)
    if n <= MAX_CHUNK_LINES:
        step_ranges = [(0, n)]
    else:
        step_ranges, i = [], 0
        while i < n:
            step_ranges.append((i, min(i + WINDOW, n)))
            if i + WINDOW >= n:
                break
            i += WINDOW - OVERLAP
    for part, (a, b) in enumerate(step_ranges, 1):
        suffix = f" (part {part})" if len(step_ranges) > 1 else ""
        text = "\n".join(lines[a:b])
        if not text.strip():
            continue
        out.append(Chunk(next_id + len(out), path, offset + a, offset + b - 1, kind, name,
                         (qual + suffix) if qual else "", lang, text))
    return out


def _call_names(node) -> set:
    names = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Name):
                names.add(f.id)
            elif isinstance(f, ast.Attribute):
                names.add(f.attr)
    return names


def _chunk_python(path, text, lines, next_id):
    tree = ast.parse(text)
    chunks, claimed = [], set()

    def add(node, kind, qual, name, end=None):
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        end = end or node.end_lineno
        pieces = _windows(path, "python", lines[start - 1:end], start, kind, name, qual, next_id + len(chunks))
        for p in pieces:
            p.calls = _call_names(node)
        chunks.extend(pieces)
        claimed.update(range(start, end + 1))

    def visit(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add(node, "method" if prefix else "function", prefix + node.name, node.name)
            elif isinstance(node, ast.ClassDef):
                qual = prefix + node.name
                methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
                if methods:  # class chunk = header up to first member; members chunked separately
                    add(node, "class", qual, node.name, end=min(methods[0].lineno - 1, node.end_lineno) or node.lineno)
                    visit(node.body, qual + ".")
                else:
                    add(node, "class", qual, node.name)

    visit(tree.body, "")
    # everything not inside a def/class -> module-level chunks (imports, constants, scripts)
    rest, run_start = [], None
    for ln in range(1, len(lines) + 2):
        free = ln <= len(lines) and ln not in claimed
        if free and run_start is None:
            run_start = ln
        if not free and run_start is not None:
            rest.append((run_start, ln - 1))
            run_start = None
    for a, b in rest:
        seg = lines[a - 1:b]
        if "".join(seg).strip():
            chunks.extend(_windows(path, "python", seg, a, "module", "", "", next_id + len(chunks)))
    return chunks


def _chunk_by_patterns(path, lang, lines, next_id):
    pats = PATTERNS[lang]
    marks = []  # (line_index, kind, name)
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("//", "#", "*", "/*")):
            continue
        for kind, rx in pats:
            m = rx.match(line)
            if m:
                marks.append((i, kind, m.group("name")))
                break
    if not marks:
        return None
    chunks = []
    if marks[0][0] > 0:
        chunks += _windows(path, lang, lines[:marks[0][0]], 1, "module", "", "", next_id)
    for idx, (i, kind, name) in enumerate(marks):
        j = marks[idx + 1][0] if idx + 1 < len(marks) else len(lines)
        # trim trailing blank lines
        while j > i + 1 and not lines[j - 1].strip():
            j -= 1
        chunks += _windows(path, lang, lines[i:j], i + 1, kind, name, name, next_id + len(chunks))
    return chunks


def chunk_file(path: str, lang: str, text: str, next_id: int) -> list:
    lines = text.splitlines()
    if not lines:
        return []
    chunks = None
    if lang == "python":
        try:
            chunks = _chunk_python(path, text, lines, next_id)
        except SyntaxError:
            chunks = None
    elif lang in PATTERNS:
        chunks = _chunk_by_patterns(path, lang, lines, next_id)
    if not chunks:
        kind = "doc" if lang in {"markdown", "plaintext", "json", "yaml", "ini"} else "block"
        chunks = _windows(path, lang, lines, 1, kind, "", "", next_id)
        if len(lines) <= MAX_CHUNK_LINES:
            for c in chunks:
                c.qualname = ""
    for k, c in enumerate(chunks):
        c.id = next_id + k
    return chunks
