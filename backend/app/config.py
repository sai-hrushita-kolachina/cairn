import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PRESETS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-4.1-mini"),
}
ALLOWED = sorted([*PRESETS, "custom", "demo"])


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ProviderConf:
    name: str
    base_url: str
    api_key: str
    model: str
    reasoning: str | None = None 

    @property
    def configured(self) -> bool:
        return self.name in {"demo", "ollama"} or bool(self.api_key)

    @property
    def label(self) -> str:
        return f"{self.name} · {self.model}"


def _provider(name: str) -> ProviderConf:
    up = name.upper()
    reasoning = os.getenv(f"{up}_REASONING_EFFORT") or (os.getenv("REASONING_EFFORT") if name == "gemini" else None)
    if name in PRESETS:
        base_url, key_env, model_env, default_model = PRESETS[name]
        api_key = os.getenv(key_env, "") or ("ollama" if name == "ollama" else "")
        return ProviderConf(name, base_url, api_key, os.getenv(model_env, default_model), reasoning)
    if name == "custom":
        return ProviderConf(name, os.getenv("LLM_BASE_URL", ""), os.getenv("LLM_API_KEY", ""), os.getenv("LLM_MODEL", ""), reasoning)
    if name == "demo":
        return ProviderConf("demo", "", "", "demo-scripted-agent")
    raise ValueError(f"Unknown provider '{name}'. Use one of: {', '.join(ALLOWED)}")


@dataclass(frozen=True)
class Settings:
    providers: tuple
    max_steps: int
    max_revisions: int
    embeddings: str
    embedding_model: str
    data_dir: Path
    allow_local_paths: bool
    max_repo_mb: int
    enable_patch_verify: bool
    test_command: str
    test_timeout: int
    cors_origins: list

    @property
    def active_providers(self) -> list:
        return [p for p in self.providers if p.configured]

    @property
    def provider(self) -> str:
        first = (self.active_providers or self.providers)[0]
        return first.name

    @property
    def model(self) -> str:
        return (self.active_providers or self.providers)[0].model

    @property
    def llm_configured(self) -> bool:
        return bool(self.active_providers)


@lru_cache
def get_settings() -> Settings:
    raw = os.getenv("PROVIDER_ORDER") or os.getenv("PROVIDER", "groq")
    names, seen = [], set()
    for n in (x.strip().lower() for x in raw.split(",")):
        if n and n not in seen:
            seen.add(n)
            names.append(n)
    data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        providers=tuple(_provider(n) for n in names),
        max_steps=int(os.getenv("MAX_STEPS", "12")),
        max_revisions=int(os.getenv("MAX_REVISIONS", "2")),
        embeddings=os.getenv("EMBEDDINGS", "bm25").strip().lower(),
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
        data_dir=data_dir,
        allow_local_paths=_bool("ALLOW_LOCAL_PATHS", True),
        max_repo_mb=int(os.getenv("MAX_REPO_MB", "80")),
        enable_patch_verify=_bool("ENABLE_PATCH_VERIFY", False),
        test_command=os.getenv("TEST_COMMAND", "pytest -x -q"),
        test_timeout=int(os.getenv("TEST_TIMEOUT_SECONDS", "120")),
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()],
    )
