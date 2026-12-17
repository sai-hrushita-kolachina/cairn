"""Repository file discovery: skips vendored/build output, binaries and huge files."""
import os
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build",
    ".next", ".nuxt", "target", "vendor", ".idea", ".vscode", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".tox", "coverage", ".gradle", "Pods", ".terraform", "site-packages",
}

LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".go": "go", ".rs": "rust", ".java": "java",
    ".kt": "kotlin", ".cs": "csharp", ".rb": "ruby", ".php": "php", ".c": "c", ".h": "c",
    ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp", ".swift": "swift", ".scala": "scala",
    ".sh": "bash", ".sql": "sql", ".html": "xml", ".css": "css", ".scss": "scss", ".vue": "xml",
    ".md": "markdown", ".rst": "markdown", ".txt": "plaintext", ".json": "json", ".yaml": "yaml",
    ".yml": "yaml", ".toml": "ini", ".ini": "ini", ".cfg": "ini", ".env.example": "bash",
}
NAMED_FILES = {"Dockerfile": "dockerfile", "Makefile": "makefile"}

# Generated lock/manifest files are huge, keyword-dense and never what a question is about.
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", "composer.lock",
              "Cargo.lock", "poetry.lock", "Pipfile.lock", "go.sum", "Gemfile.lock"}

MAX_FILE_BYTES = 400_000


def language_for(path: str) -> str | None:
    name = os.path.basename(path)
    if name in NAMED_FILES:
        return NAMED_FILES[name]
    return LANG_BY_EXT.get(os.path.splitext(name)[1].lower())


def is_binary(sample: bytes) -> bool:
    return b"\x00" in sample


def iter_files(root: Path, max_total_bytes: int):
    """Yield (relative_posix_path, text) for indexable files, honouring a total size cap."""
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        for fname in sorted(filenames):
            full = Path(dirpath) / fname
            rel = full.relative_to(root).as_posix()
            if fname in SKIP_FILES or fname.endswith(".min.js") or language_for(rel) is None:
                continue
            try:
                size = full.stat().st_size
                if size == 0 or size > MAX_FILE_BYTES:
                    continue
                raw = full.read_bytes()
            except OSError:
                continue
            if is_binary(raw[:2048]):
                continue
            total += size
            if total > max_total_bytes:
                return
            yield rel, raw.decode("utf-8", errors="replace")
