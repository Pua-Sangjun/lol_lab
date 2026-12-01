"""심화 F2013 — HTML · CSS · JavaScript 화면을 위한 API 서버.

    uvicorn server:app --reload          → http://127.0.0.1:8000

화면(web/)과 서버를 분리하고, 요청 · 응답 형식은 아래 pydantic 모델로 정의한다.
RAG 파이프라인은 Streamlit 화면과 같은 ragapp 패키지를 그대로 쓴다.

    GET  /api/status    색인 건수 · 키 설정 여부 · 면책 안내
    GET  /api/items     항목 목록 (3D 모델 정보는 빼서 가볍게)
    GET  /api/model/ID  3D 모델 정보 (경량 모델이 있으면 그것, 없으면 원본 OBJ 목록 + 변환 시작)
    POST /api/collect   문서 수집 (진행 상태를 화면에 단계별로 보여 주려고 답변과 나눴다)
    POST /api/answer    근거 기반 답변 + 인용된 근거
    POST /api/explore   자연어 조건으로 항목 탐색
"""

import logging
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import assets3d
from ragapp import domain, features
from ragapp.config import MissingKeyError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("server")

app = FastAPI(title=f"{domain.SERVICE_NAME} API")
app.add_middleware(GZipMiddleware, minimum_size=1024)   # JSON · JS · 모델 응답 압축


@app.middleware("http")
async def revalidate_web_files(request, call_next):
    """캐시 규칙. 화면 파일(HTML · JS · CSS)은 매번 바뀌었는지 확인하게 한다 — 고친 뒤에도 브라우저가 예전 파일을 쓰지 않게
    (바뀌지 않았으면 304로 끝나 거의 느려지지 않는다). 정적 자산(모델 · 아이콘 · 음성)은 오래 캐시한다."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/app/static/"):
        # 3D 모델 · 아이콘 · 음성: 바뀌는 일이 거의 없다 → 7일 동안 다시 묻지 않는다
        response.headers["Cache-Control"] = "public, max-age=604800"
    elif path == "/" or path.endswith((".html", ".js", ".css")):
        response.headers["Cache-Control"] = "no-cache"
    return response

Task = Literal["qa", "play", "counter", "patch", "story"]


# ── 요청 · 응답 형식 ────────────────────────────────────────────────
class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    item_id: str
    task: Task = "qa"
    input: str = Field("", description="질문(qa). 특화 기능(play · counter · patch · story)은 비워 둔다")
    history: list[Message] = []


class Source(BaseModel):
    number: int
    label: str = ""   # 화면에 보일 번호. 같은 문서의 여러 부분을 인용하면 '5·6'
    kind: Literal["meta", "item", "rune", "universe", "patch", "wiki"]
    kind_label: str
    title: str
    url: str


class CollectResponse(BaseModel):
    queries: list[str]
    cached_queries: list[str]
    kept: list[str]
    dropped: list[str]
    new_chunks: int


class SkillVideo(BaseModel):
    slot: str
    label: str
    mp4: str
    webm: str


class AnswerResponse(BaseModel):
    answer: str
    cited: list[Source]
    small_talk: bool = False   # 인사 · 감사 답 (문서를 찾지 않아 근거가 없다)
    videos: list[SkillVideo] = []   # 질문한 스킬의 공식 영상


class ExploreRequest(BaseModel):
    condition: str = Field(..., min_length=1)


class ExploreItem(BaseModel):
    id: str
    label: str
    name: str
    title: str
    icon: str
    roles: list[str]
    region: str
    difficulty: int
    difficulty_text: str
    splash: str
    loading: str
    model: list[dict] = []
    reason: str


class ExploreResponse(BaseModel):
    applied: str = Field("", description="코드가 적용한 조건")
    unsupported: list[str] = Field([], description="데이터에 없어 반영하지 못한 조건")
    total: int
    results: list[ExploreItem]


# ── 오류 응답: 화면에는 안내 문구만 보낸다 (NF2004) ──────────────────
@app.exception_handler(MissingKeyError)
def missing_key(_: Request, __: MissingKeyError):
    return JSONResponse(status_code=503, content={"detail": "API 키가 설정되지 않았습니다. 서버의 .env를 확인하세요."})


@app.exception_handler(Exception)
def unexpected(_: Request, error: Exception):
    log.exception("처리 실패", exc_info=error)
    return JSONResponse(status_code=500, content={"detail": "요청을 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요."})


def _check(request: AskRequest) -> str:
    if request.item_id not in domain.items_by_id():
        raise HTTPException(404, "없는 항목입니다.")
    if request.task == "qa" and not request.input.strip():
        raise HTTPException(422, "내용을 입력해 주세요.")
    return features.task_question(request.task, request.input.strip())


# ── 엔드포인트 ──────────────────────────────────────────────────────
@app.get("/api/status")
def get_status() -> dict:
    return features.status()


@app.get("/api/items")
def get_items() -> list[dict]:
    return [{**{k: v for k, v in domain.item_card(i).items() if k != "model"},
             "icon": assets3d.icon_url(i), "voice": assets3d.voice_url(i["id"])}
            for i in domain.load_items()]


@app.get("/api/model/{item_id}")
def get_model(item_id: str) -> dict:
    item = domain.items_by_id().get(item_id)
    if not item:
        raise HTTPException(404, "없는 항목입니다.")
    return assets3d.model_for_view(item_id, domain.load_models().get(item_id, []))


@app.post("/api/collect", response_model=CollectResponse)
def post_collect(request: AskRequest):
    history = [m.model_dump() for m in request.history] if request.task == "qa" else []
    return features.collect(request.item_id, _check(request), task=request.task, history=history)


@app.post("/api/answer", response_model=AnswerResponse)
def post_answer(request: AskRequest):
    question = _check(request)
    history = [m.model_dump() for m in request.history] if request.task == "qa" else []
    result = features.answer(request.item_id, question, history, request.task)
    return {"answer": result["answer"], "cited": result["cited"], "small_talk": result.get("small_talk", False),
            "videos": result.get("videos", [])}


@app.post("/api/explore", response_model=ExploreResponse)
def post_explore(request: ExploreRequest):
    return features.explore(request.condition.strip())


# Streamlit과 같은 경로(/app/static)로 경량 모델을 준다
assets3d.STATIC.mkdir(parents=True, exist_ok=True)
app.mount("/app/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
