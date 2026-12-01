"""Vector Store 영역 — Chroma 컬렉션 두 개. (F2002 · F2005 · F2006)

    champion_meta   챔피언 메타데이터. 챔피언당 청크 1개, 청크 ID = 챔피언 ID → 다시 색인해도 덮어쓰기만 된다.
    champion_docs   외부 문서 청크(유니버스 · 패치 노트 · 위키백과). 청크 ID = "챔피언 ID:문서 ID:순번"
                    → 여러 챔피언이 같은 문서(예: 지역 문서)를 모아도 서로 덮어쓰지 않는다.
"""

from datetime import date
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from . import domain
from .config import settings
from .llm import get_embeddings

META, DOCS = "champion_meta", "champion_docs"


@lru_cache(maxsize=2)
def collection(name: str) -> Chroma:
    return Chroma(
        collection_name=name,
        embedding_function=get_embeddings(),
        persist_directory=str(settings.chroma_dir),
        collection_metadata={"hnsw:space": "cosine"},
    )


@lru_cache(maxsize=1)
def _client():
    import chromadb

    return chromadb.PersistentClient(path=str(settings.chroma_dir))


def _reopen() -> None:
    """DB 연결을 새로 연다. Streamlit과 웹 서버(FastAPI)가 같은 DB를 함께 쓰면, 한쪽이 추가한 문서를
    다른 쪽의 열린 연결은 모른다 → 그 문서를 찾을 때 'Error finding id' 오류가 난다(실측). 연결 캐시를 비우고 다시 연다."""
    from chromadb.api.client import SharedSystemClient

    collection.cache_clear()
    _client.cache_clear()
    SharedSystemClient.clear_system_cache()


def _retry(action):
    """DB 작업을 하고, 실패하면 연결을 새로 열어 한 번만 다시 한다."""
    try:
        return action()
    except Exception:
        _reopen()
        return action()


def count(name: str) -> int:
    """색인된 청크 수. 키 없이도 확인할 수 있게 chromadb로 직접 센다. (클라이언트는 한 번만 연다)"""
    if not settings.chroma_dir.exists():
        return 0
    try:
        return _client().get_collection(name).count()
    except Exception:
        return 0


# ── RAG 1: 항목 메타데이터 ──────────────────────────────────────────

def index_items(items: list[dict], batch: int = 100) -> int:
    store = collection(META)
    for start in range(0, len(items), batch):
        part = items[start:start + batch]
        store.add_documents(
            [Document(page_content=domain.item_text(i), metadata=domain.item_metadata(i)) for i in part],
            ids=[i["id"] for i in part],
        )
    return count(META)


def get_item_chunk(item_id: str) -> Document | None:
    found = _retry(lambda: collection(META).get(ids=[item_id], include=["documents", "metadatas"]))
    if not found["ids"]:
        return None
    return Document(id=item_id, page_content=found["documents"][0], metadata=found["metadatas"][0])


def search_items(query: str, k: int, where: dict | None = None) -> list[Document]:
    """메타데이터 색인 의미 검색. where가 있으면 그 조건을 만족하는 챔피언 안에서만 찾는다."""
    return _retry(lambda: collection(META).similarity_search(query, k=k, filter=where))


# ── RAG 2: 외부 문서 ────────────────────────────────────────────────

def splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )


def index_document(item: dict, page: dict, query: str, source_kind: str) -> int:
    """문서 한 건을 청킹해 색인한다. 같은 항목 · 문서의 이전 청크는 먼저 지운다(설정이 바뀌어도 남지 않게)."""
    _retry(lambda: collection(DOCS).delete(where={"$and": [{"item_id": item["id"]}, {"doc_id": page["doc_id"]}]}))
    chunks = [c for c in splitter().split_text(page["text"]) if c.strip()]
    if not chunks:
        return 0
    metadata = {
        "item_id": item["id"],
        "item_title": domain.item_label(item),
        "doc_id": page["doc_id"],
        "title": page["title"],
        "url": page["url"],
        "query": query,
        "collected_at": date.today().isoformat(),
        "source_kind": source_kind,
    }
    docs = [Document(page_content=c, metadata={**metadata, "chunk": n}) for n, c in enumerate(chunks)]
    ids = [f"{item['id']}:{page['doc_id']}:{n}" for n in range(len(chunks))]
    _retry(lambda: collection(DOCS).add_documents(docs, ids=ids))
    return len(chunks)


def search_documents(item_id: str, query: str, k: int, search_type: str | None = None) -> list[Document]:
    """선택한 항목으로 범위를 좁혀(item_id 필터) 검색한다. (F2014)

    mmr(기본): 유사도 상위 fetch_k개를 넉넉히 가져온 뒤, 이미 고른 청크와 비슷한 청크는 뒤로 미루며 k개를 고른다
              → 같은 문서의 이어진 청크(겹치는 200자 포함)가 근거를 독차지하지 않는다.
    similarity: 유사도 순서대로 k개.
    """
    search_type = search_type or settings.search_type
    where = {"item_id": item_id}
    if search_type == "mmr":
        return _retry(lambda: collection(DOCS).max_marginal_relevance_search(
            query, k=k, fetch_k=settings.fetch_k, lambda_mult=settings.mmr_lambda, filter=where))
    return _retry(lambda: collection(DOCS).similarity_search(query, k=k, filter=where))


def get_documents(item_id: str, source_kind: str) -> list[Document]:
    """이 항목이 모은 문서 중 한 종류(예: 패치 노트)의 청크 전부. 검색 순위와 상관없이 꼭 넣어야 할 근거를 꺼낼 때 쓴다."""
    found = _retry(lambda: collection(DOCS).get(
        where={"$and": [{"item_id": item_id}, {"source_kind": source_kind}]}, include=["documents", "metadatas"]))
    return [Document(page_content=text, metadata=meta) for text, meta in zip(found["documents"], found["metadatas"])]
