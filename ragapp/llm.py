"""LLM · 임베딩 클라이언트. GMS(OpenAI 호환 API)를 쓴다. 키는 환경변수에서만 읽는다. (NF2003)"""

import json
import re
from functools import lru_cache

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from .config import MissingKeyError, settings


def _key() -> str:
    if not settings.gms_key:
        raise MissingKeyError("GMS_KEY가 설정되지 않았습니다.")
    return settings.gms_key


@lru_cache(maxsize=1)
def get_chat() -> ChatOpenAI:
    return ChatOpenAI(model=settings.chat_model, api_key=_key(), base_url=settings.base_url)


@lru_cache(maxsize=1)
def get_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(model=settings.embed_model, api_key=_key(), base_url=settings.base_url)


def ask(prompt: str) -> str:
    return get_chat().invoke(prompt).content


def parse_json(text: str):
    """LLM 응답에서 JSON을 꺼낸다. 코드 블록(```json)이 붙어 와도 처리한다. 실패하면 None."""
    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
