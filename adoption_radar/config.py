"""Configuration: the curated repo basket and runtime settings.

The basket is a hardcoded list of well-known, **public** open-source AI / agent
developer tools. This is the single source of truth for "what we track"; the
store seeds itself from this list and the query layer validates slugs against it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from .models import Repo

#: Default location of the on-disk SQLite database (the committed seed DB).
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sample.db"

#: GitHub REST API base URL.
GITHUB_API_BASE = "https://api.github.com"


#: The curated basket of tracked tools. All are real, public GitHub repos.
TRACKED_REPOS: List[Repo] = [
    Repo(
        slug="langchain-ai/langchain",
        display_name="LangChain",
        category="framework",
        description="Framework for building LLM-powered applications and chains.",
        homepage="https://www.langchain.com",
    ),
    Repo(
        slug="ggml-org/llama.cpp",
        display_name="llama.cpp",
        category="inference",
        description="LLM inference in C/C++ runnable on commodity hardware.",
        homepage="https://github.com/ggml-org/llama.cpp",
    ),
    Repo(
        slug="ollama/ollama",
        display_name="Ollama",
        category="inference",
        description="Run and manage large language models locally.",
        homepage="https://ollama.com",
    ),
    Repo(
        slug="vllm-project/vllm",
        display_name="vLLM",
        category="inference",
        description="High-throughput, memory-efficient LLM serving engine.",
        homepage="https://docs.vllm.ai",
    ),
    Repo(
        slug="microsoft/autogen",
        display_name="AutoGen",
        category="agents",
        description="Framework for building multi-agent LLM applications.",
        homepage="https://microsoft.github.io/autogen",
    ),
    Repo(
        slug="crewAIInc/crewAI",
        display_name="CrewAI",
        category="agents",
        description="Framework for orchestrating role-playing autonomous agents.",
        homepage="https://www.crewai.com",
    ),
    Repo(
        slug="run-llama/llama_index",
        display_name="LlamaIndex",
        category="framework",
        description="Data framework for connecting LLMs to external data (RAG).",
        homepage="https://www.llamaindex.ai",
    ),
    Repo(
        slug="langgenius/dify",
        display_name="Dify",
        category="platform",
        description="Open-source platform for building and operating LLM apps.",
        homepage="https://dify.ai",
    ),
    Repo(
        slug="hwchase17/langgraph",
        display_name="LangGraph",
        category="agents",
        description="Library for building stateful, multi-actor LLM agent graphs.",
        homepage="https://langchain-ai.github.io/langgraph",
    ),
    Repo(
        slug="huggingface/transformers",
        display_name="Transformers",
        category="framework",
        description="State-of-the-art pretrained models for text, vision, and audio.",
        homepage="https://huggingface.co/docs/transformers",
    ),
    Repo(
        slug="open-webui/open-webui",
        display_name="Open WebUI",
        category="platform",
        description="Self-hosted, extensible web UI for running local LLMs.",
        homepage="https://openwebui.com",
    ),
    Repo(
        slug="comfyanonymous/ComfyUI",
        display_name="ComfyUI",
        category="platform",
        description="Node-based UI for building generative image/diffusion pipelines.",
        homepage="https://github.com/comfyanonymous/ComfyUI",
    ),
]


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the SDK.

    Attributes:
        db_path: Path to the SQLite database file.
        github_token: Optional GitHub token to raise API rate limits. Pulled
            from the ``GITHUB_TOKEN`` env var by default.
        request_timeout: Per-request HTTP timeout in seconds.
        user_agent: User-Agent header sent to the GitHub API.
    """

    db_path: Path = DEFAULT_DB_PATH
    github_token: Optional[str] = None
    request_timeout: float = 15.0
    user_agent: str = "ai-adoption-radar/0.1 (+https://github.com/hagestedt)"

    @classmethod
    def from_env(cls, db_path: Optional[Path] = None) -> "Settings":
        """Build settings from environment variables.

        Reads ``GITHUB_TOKEN`` (optional) and ``ADOPTION_RADAR_DB`` (optional
        DB path override). An explicit ``db_path`` argument takes precedence
        over the env var.

        Returns:
            A populated :class:`Settings` instance.
        """
        env_db = os.environ.get("ADOPTION_RADAR_DB")
        resolved_db = db_path or (Path(env_db) if env_db else DEFAULT_DB_PATH)
        return cls(
            db_path=resolved_db,
            github_token=os.environ.get("GITHUB_TOKEN") or None,
        )


def repo_index() -> Dict[str, Repo]:
    """Return a mapping of ``slug -> Repo`` for the tracked basket."""
    return {r.slug: r for r in TRACKED_REPOS}


def resolve_repo(identifier: str) -> Optional[Repo]:
    """Resolve a repo by exact slug, case-insensitive slug, or display name.

    Args:
        identifier: A slug (``owner/name``), a bare repo name, or a display
            name (case-insensitive).

    Returns:
        The matching :class:`Repo`, or ``None`` if nothing matches.
    """
    if not identifier:
        return None
    ident = identifier.strip()
    by_slug = repo_index()
    if ident in by_slug:
        return by_slug[ident]

    lowered = ident.lower()
    for repo in TRACKED_REPOS:
        if repo.slug.lower() == lowered:
            return repo
        if repo.display_name.lower() == lowered:
            return repo
        if repo.name.lower() == lowered:
            return repo
    return None


__all__ = [
    "DEFAULT_DB_PATH",
    "GITHUB_API_BASE",
    "TRACKED_REPOS",
    "Settings",
    "repo_index",
    "resolve_repo",
]
