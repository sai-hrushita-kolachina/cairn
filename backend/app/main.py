import json
import logging

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .agent.loop import run_agent
from .auth.routes import router as auth_router, current_user
from .auth.store import init_db, User
from .config import get_settings
from .indexer.index import PathError
from .repos import Registry, RepoError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()
registry = Registry(settings)

app = FastAPI(title="Cairn", description="A code-reading agent", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth_router)
@app.on_event("startup")
def startup():
    init_db()


class AddRepo(BaseModel):
    kind: str = Field(pattern="^(path|git)$")
    value: str = Field(min_length=1, max_length=500)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list = Field(default_factory=list, max_length=40)


def _repo(repo_id: str, user_id: str):
    try:
        return registry.get(repo_id, user_id)
    except KeyError:
        raise HTTPException(404, "Repository not found.")


def _ready(repo_id: str, user_id: str):
    repo = _repo(repo_id, user_id)
    if repo.status != "ready":
        raise HTTPException(409, f"Repository is {repo.status}." + (f" {repo.error}" if repo.error else ""))
    return repo


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "provider": settings.provider,
        "model": settings.model,
        "llm_configured": settings.llm_configured,
        "providers": [
            {"name": p.name, "model": p.model, "configured": p.configured}
            for p in settings.providers
        ],
        "patch_verify": settings.enable_patch_verify,
        "max_steps": settings.max_steps,
        "allow_local_paths": settings.allow_local_paths,
    }


@app.get("/api/repos")
def list_repos(user: User = Depends(current_user)):
    return registry.list(str(user.id))


@app.post("/api/repos", status_code=201)
def add_repo(body: AddRepo, user: User = Depends(current_user)):
    try:
        repo = registry.add_path(body.value, str(user.id)) if body.kind == "path" else registry.add_git(body.value, str(user.id))
    except RepoError as e:
        raise HTTPException(400, str(e))
    return repo.public()


@app.post("/api/repos/upload", status_code=201)
async def upload_repo(file: UploadFile = File(...), user: User = Depends(current_user)):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Upload a .zip archive.")
    try:
        repo = await run_in_threadpool(registry.add_zip, file.file, file.filename, str(user.id))
    except RepoError as e:
        raise HTTPException(400, str(e))
    return repo.public()


@app.get("/api/repos/{repo_id}")
def get_repo(repo_id: str, user: User = Depends(current_user)):
    return _repo(repo_id, user.id).public()


@app.delete("/api/repos/{repo_id}", status_code=204)
def delete_repo(repo_id: str, user: User = Depends(current_user)):
    _repo(repo_id, user.id)
    registry.delete(repo_id, user_id=user.id)


@app.get("/api/repos/{repo_id}/tree")
def tree(repo_id: str, user: User = Depends(current_user)):
    return _ready(repo_id, user.id).index.tree()


@app.get("/api/repos/{repo_id}/file")
def file(repo_id: str, path: str = Query(min_length=1), user: User = Depends(current_user)):
    idx = _ready(repo_id, user.id).index
    try:
        data = idx.read_file(path, 1, 6000, max_lines=6000)
    except PathError as e:
        raise HTTPException(404, str(e))
    return {
        "path": data["path"],
        "language": data["language"],
        "total_lines": data["total_lines"],
        "truncated": data["end"] < data["total_lines"],
        "content": "\n".join(data["lines"]),
        "outline": idx.outline(data["path"]),
    }


@app.post("/api/repos/{repo_id}/chat")
async def chat(repo_id: str, body: ChatRequest, request: Request, user: User = Depends(current_user)):
    repo = _ready(repo_id, user.id)
    history = [h for h in body.history if isinstance(h, dict)]
    events = run_agent(repo.index, body.question.strip(), history, settings)
    end = object()

    async def stream():
        try:
            while True:
                if await request.is_disconnected():
                    break
                ev = await run_in_threadpool(next, events, end)
                if ev is end:
                    break
                yield f"data: {json.dumps(ev)}\n\n"
        finally:
            events.close()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
