"""실행 설정. 값은 코드가 아니라 .env(환경변수)에서 읽는다. (F2005 · F2006 · NF2003)"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _raw(name: str) -> str:
    return os.getenv(name, "").split("#")[0].strip()


def _int(name: str, default: int) -> int:
    value = _raw(name)
    return int(value) if value else default


def _float(name: str, default: float) -> float:
    value = _raw(name)
    return float(value) if value else default


@dataclass(frozen=True)
class Settings:
    gms_key: str | None
    wiki_contact: str
    base_url: str
    chat_model: str
    embed_model: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    search_type: str      # "mmr"(다양성 고려, 기본) 또는 "similarity"(유사도 순) — F2014
    fetch_k: int          # MMR: 먼저 넉넉히 가져올 후보 수
    mmr_lambda: float     # MMR: 1에 가까울수록 유사도, 0에 가까울수록 다양성
    ref_k: int
    max_queries: int
    candidates_per_query: int
    explore_candidates: int
    history_turns: int
    chroma_dir: Path
    data_dir: Path


def load_settings() -> Settings:
    return Settings(
        gms_key=os.getenv("GMS_KEY", "").strip() or None,
        wiki_contact=os.getenv("WIKI_CONTACT", "").strip(),
        base_url=os.getenv("GMS_BASE_URL", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/"),
        chat_model=os.getenv("CHAT_MODEL", "gpt-6-luna"),   # GMS 1크레딧 — 모델 비교: docs/모델_비교.md
        embed_model=os.getenv("EMBED_MODEL", "text-embedding-3-small"),
        chunk_size=_int("CHUNK_SIZE", 1000),
        chunk_overlap=_int("CHUNK_OVERLAP", 200),
        top_k=_int("TOP_K", 6),
        search_type=(_raw("SEARCH_TYPE") or "mmr").lower(),
        fetch_k=_int("FETCH_K", 20),
        mmr_lambda=_float("MMR_LAMBDA", 0.5),
        ref_k=_int("REF_K", 3),
        max_queries=_int("MAX_QUERIES", 3),
        candidates_per_query=_int("CANDIDATES_PER_QUERY", 5),
        explore_candidates=_int("EXPLORE_CANDIDATES", 20),
        history_turns=_int("HISTORY_TURNS", 6),
        chroma_dir=Path(os.getenv("CHROMA_DIR", ROOT / "chroma")),
        data_dir=ROOT / "data",
    )


settings = load_settings()


class MissingKeyError(RuntimeError):
    """GMS_KEY가 설정되지 않았다. (F2012)"""
