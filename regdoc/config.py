"""Settings (secrets from .env) and experiment config (from configs/*.yaml)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
RESULTS = ROOT / "results"
DEFAULT_CONFIG = ROOT / "configs" / "default.yaml"


class Settings(BaseSettings):
    """Secrets and endpoints. Read from environment / .env; never from YAML."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2025-04-01-preview"
    azure_openai_chat_deployment: str = ""
    azure_openai_embed_deployment: str = ""
    azure_openai_judge_deployment: str = ""

    azure_search_endpoint: str = ""
    azure_search_api_key: str = ""
    azure_search_index: str = "regdoc-fca"

    fca_handbook_api_token: str = ""
    fca_handbook_api_base: str = "https://api.handbook.fca.org.uk"

    cross_judge_provider: str = ""
    cross_judge_model: str = ""
    cross_judge_api_key: str = ""

    cost_cap_gbp: float = 5.0


# ---- Experiment config -------------------------------------------------------


class Source(BaseModel):
    id: str
    kind: Literal["handbook_api", "pdf"]
    url: str | None = None           # pdf
    module: str | None = None        # handbook_api, e.g. "PRIN"
    chapters: list[str] | None = None  # handbook_api; None = whole module

    @model_validator(mode="after")
    def _check(self) -> Source:
        if self.kind == "pdf" and not self.url:
            raise ValueError(f"{self.id}: pdf sources need a url")
        if self.kind == "handbook_api" and not self.module:
            raise ValueError(f"{self.id}: handbook_api sources need a module")
        return self


class CorpusConfig(BaseModel):
    sources: list[Source] = Field(default_factory=list)
    request_delay_seconds: float = 2.0


class ChunkingConfig(BaseModel):
    strategy: Literal["section_aware", "fixed"] = "section_aware"
    max_tokens: int = 512
    overlap_tokens: int = 64          # fixed strategy only
    subsection_break_tokens: int = 150  # section_aware: new sub-heading starts a chunk past this size


class RetrievalConfig(BaseModel):
    mode: Literal["bm25", "vector", "hybrid"] = "hybrid"
    top_k: int = 5
    rerank: Literal["none", "llm", "cross_encoder"] = "none"


class GuardConfig(BaseModel):
    strategy: Literal["none", "score_threshold", "abstain_prompt", "self_check", "conformal"] = "none"
    score_threshold: float | None = None
    conformal_alpha: float = 0.10
    conformal_score: Literal["top_retrieval_score", "self_check_support"] = "top_retrieval_score"


class GenerationConfig(BaseModel):
    temperature: float = 0.0
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] = "none"
    seed: int = 42
    max_output_tokens: int = 600
    structured_output: bool = True


class CostScenario(BaseModel):
    k: float
    note: str = ""


class EvaluationConfig(BaseModel):
    penalty_k: float = 4
    penalty_k_sweep: list[float] = Field(default_factory=lambda: list(range(1, 10)))
    cost_scenarios: dict[str, CostScenario] = Field(default_factory=dict)
    counterfactual_canaries: bool = True
    judge_trials: int = 5
    bootstrap_resamples: int = 2000
    seed: int = 42


class CostConfig(BaseModel):
    confirm_over_calls: int = 50
    prices_gbp_per_million: dict[str, float | None] = Field(default_factory=dict)


class ExperimentConfig(BaseModel):
    corpus: CorpusConfig = CorpusConfig()
    chunking: ChunkingConfig = ChunkingConfig()
    retrieval: RetrievalConfig = RetrievalConfig()
    guard: GuardConfig = GuardConfig()
    generation: GenerationConfig = GenerationConfig()
    evaluation: EvaluationConfig = EvaluationConfig()
    cost: CostConfig = CostConfig()


def load_config(path: str | Path = DEFAULT_CONFIG) -> ExperimentConfig:
    with open(path, encoding="utf-8") as f:
        return ExperimentConfig.model_validate(yaml.safe_load(f) or {})


@lru_cache
def get_settings() -> Settings:
    return Settings()
