"""Repository registry: add from a local path, a git URL or a zip & index in a background thread."""
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

from .config import Settings
from .indexer.index import RepoIndex

log = logging.getLogger("cairn.repos")
GIT_URL = re.compile(r"^(https?://|ssh://|git@)[^\s]+$")


class RepoError(ValueError):
    pass


@dataclass
class Repo:
    id: str
    name: str
    source: str
    kind: str  # path | git | zip
    root: Path
    status: str = "queued"  # queued | cloning | indexing | ready | error
    files_indexed: int = 0
    error: str = ""
    created: float = field(default_factory=time.time)
    user_id: str = field(default_factory=lambda: "")  # NEW
    index: RepoIndex | None = None

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "source": self.source, "kind": self.kind, "status": self.status,
                "files_indexed": self.files_indexed, "error": self.error, "stats": self.index.stats if self.index else None}


class Registry:
    def __init__(self, settings: Settings):
        self.s = settings
        self.repos: Dict[str, Dict[str, Repo]] = {}
        self.lock = threading.Lock()
        self.store = settings.data_dir / "repos.json"
        self.clone_dir = settings.data_dir / "repos"
        self.clone_dir.mkdir(parents=True, exist_ok=True)
        self._load()

    # persistance
    def _save(self):
        data = []
        for user_repos in self.repos.values():
            for repo in user_repos.values():
                data.append({
                    "id": repo.id,
                    "name": repo.name,
                    "source": repo.source,
                    "kind": repo.kind,
                    "root": str(repo.root),
                    "created": repo.created,
                    "user_id": repo.user_id,
                })
        self.store.write_text(json.dumps(data, indent=2))

    def _load(self):
        if not self.store.exists():
            return
        try:
            for d in json.loads(self.store.read_text()):
                root = Path(d["root"])
                if root.exists():
                    repo = Repo(
                        d["id"],
                        d["name"],
                        d["source"],
                        d["kind"],
                        root,
                        created=d.get("created", time.time()),
                        user_id=d.get("user_id", ""),
                    )
                    user_dict = self.repos.setdefault(repo.user_id, {})
                    repo_dict = self.repos[repo.user_id]
                    repo_dict[repo.id] = repo
                    self._spawn(repo)
        except (json.JSONDecodeError, KeyError):
            log.warning("could not read %s", self.store)

    # public API 
    def get(self, repo_id: str, user_id: str) -> Repo:
        user_id = str(user_id)
        try:
            return self.repos[user_id][repo_id]
        except KeyError:
            raise KeyError(repo_id)

    def list(self, user_id: str) -> list:
        user_id = str(user_id)
        return [r.public() for r in self.repos.get(user_id, {}).values()]

    def add_path(self, path: str, user_id: str) -> Repo:
        user_id = str(user_id)
        if not self.s.allow_local_paths:
            raise RepoError("Local paths are disabled on this server (ALLOW_LOCAL_PATHS=false).")
        root = Path(path).expanduser().resolve()
        if not root.is_dir():
            raise RepoError(f"Not a directory: {root}")
        # find existing repo for this user
        existing = next(
            (r for r in self.repos.get(user_id, {}).values()
             if r.kind == "path" and r.root == root),
            None
        )
        if existing:  # adding the same folder twice just selects it
            return existing
        return self._register(root.name or "repo", str(root), "path", root, uuid.uuid4().hex[:10], user_id)

    def add_git(self, url: str, user_id: str) -> Repo:
        user_id = str(user_id)
        url = url.strip()
        if url.startswith("-") or not GIT_URL.match(url):
            raise RepoError("Enter a git URL starting with https://, ssh:// or git@.")
        name = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or "repo"
        repo_id = uuid.uuid4().hex[:10]
        return self._register(name, url, "git", self.clone_dir / repo_id, repo_id, user_id)

    def add_zip(self, fileobj, filename: str, user_id: str) -> Repo:
        user_id = str(user_id)
        repo_id = uuid.uuid4().hex[:10]
        dest = self.clone_dir / repo_id
        dest.mkdir(parents=True)
        limit = self.s.max_repo_mb * 1024 * 1024
        try:
            with zipfile.ZipFile(fileobj) as z:
                if sum(i.file_size for i in z.infolist()) > limit:
                    raise RepoError(f"Archive is larger than {self.s.max_repo_mb} MB uncompressed.")
                for info in z.infolist():
                    target = (dest / info.filename).resolve()
                    if dest.resolve() not in target.parents and target != dest.resolve():
                        raise RepoError("Archive contains unsafe paths.")
                z.extractall(dest)
        except zipfile.BadZipFile as e:
            shutil.rmtree(dest, ignore_errors=True)
            raise RepoError("That file is not a valid zip archive.") from e
        except RepoError:
            shutil.rmtree(dest, ignore_errors=True)
            raise

        entries = [p for p in dest.iterdir() if p.name != "__MACOSX"]
        root = entries[0] if len(entries) == 1 and entries[0].is_dir() else dest
        name = Path(filename).stem or root.name
        return self._register(name, filename, "zip", root, repo_id, user_id)

    def delete(self, repo_id: str, user_id: str):
        user_id = str(user_id)
        repo = self.get(repo_id, user_id)
        with self.lock:
            user_dict = self.repos[user_id]
            user_dict.pop(repo_id, None)
            self._save()
        if repo.kind in {"git", "zip"}:
            shutil.rmtree(self.clone_dir / repo.id, ignore_errors=True)

    # ── internals ────────────────────────────────────────────────────────────
    def _register(self, name, source, kind, root, repo_id, user_id) -> Repo:
        repo_id = repo_id or uuid.uuid4().hex[:10]
        user_id = str(user_id)
        repo = Repo(
            id=repo_id,
            name=name,
            source=source,
            kind=kind,
            root=root,
            user_id=user_id,
        )
        with self.lock:
            self.repos.setdefault(user_id, {})[repo_id] = repo
            self._save()
        self._spawn(repo)
        return repo

    def _spawn(self, repo: Repo):
        threading.Thread(target=self._ingest, args=(repo,), daemon=True, name=f"index-{repo.id}").start()

    def _ingest(self, repo: Repo):
        try:
            if repo.kind == "git" and not repo.root.exists():
                repo.status = "cloning"
                proc = subprocess.run(
                    ["git", "clone", "--depth", "1", "--single-branch", "--", repo.source, str(repo.root)],
                    capture_output=True,
                    text=True,
                    timeout=240,
                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                )
                if proc.returncode != 0:
                    raise RepoError("git clone failed: " + (proc.stderr.strip().splitlines() or ["unknown error"])[-1])
            repo.status = "indexing"
            idx = RepoIndex(repo.root, repo.name)

            def progress(n):
                repo.files_indexed = n

            idx.build(self.s.max_repo_mb * 1024 * 1024, progress)
            if not idx.files:
                raise RepoError("No indexable source files were found in this repository.")
            repo.files_indexed = len(idx.files)
            repo.index = idx
            repo.status = "ready"
        except Exception as e:  # noqa: BLE001
            log.exception("ingest failed for %s", repo.id)
            repo.status, repo.error = "error", str(e) if isinstance(e, RepoError) else f"{e.__class__.__name__}: {e}"