"""외부 호출 공통 규칙 (NF2006). 모든 외부 출처가 이 함수를 거친다.

    - User-Agent에 앱 이름과 연락처(WIKI_CONTACT)를 넣는다.
    - 같은 호스트에는 최소 간격을 두고 호출한다.
    - 429 · 5xx · 네트워크 오류는 Retry-After 또는 지수 백오프로 다시 시도한다.
"""

import logging
import threading
import time
from urllib.parse import urlparse

import requests

from .config import settings

log = logging.getLogger(__name__)

USER_AGENT = (
    f"RiftLab/0.3 ({settings.wiki_contact}) python-requests"
    if settings.wiki_contact
    else "RiftLab/0.3 python-requests"
)

# 호스트별 최소 호출 간격(초). 위키백과는 연락처가 없으면 분당 10회 한도라 6.5초.
INTERVALS = {
    "ko.wikipedia.org": 0.5 if settings.wiki_contact else 6.5,
    "www.wikidata.org": 0.5 if settings.wiki_contact else 6.5,
}
DEFAULT_INTERVAL = 1.0

_lock = threading.Lock()
_last_call: dict[str, float] = {}


def _wait_turn(host: str) -> None:
    with _lock:
        delay = _last_call.get(host, 0.0) + INTERVALS.get(host, DEFAULT_INTERVAL) - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _last_call[host] = time.monotonic()


def get(url: str, params: dict | None = None, max_retries: int = 4) -> requests.Response:
    """예절 규칙을 지켜 GET 한다. 끝내 실패하면 RuntimeError."""
    try:
        USER_AGENT.encode("latin-1")
    except UnicodeEncodeError as error:
        raise RuntimeError("WIKI_CONTACT에는 영문 이메일이나 URL만 쓸 수 있습니다.") from error

    host, wait = urlparse(url).netloc, 2.0
    for attempt in range(1, max_retries + 1):
        _wait_turn(host)
        try:
            response = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=20)
        except requests.RequestException as error:
            log.warning("%s 요청 실패 (%d/%d): %s", host, attempt, max_retries, error)
            time.sleep(wait)
            wait *= 2
            continue
        if response.status_code == 200:
            return response
        if response.status_code == 429 or response.status_code >= 500:
            retry_after = float(response.headers.get("Retry-After") or wait)
            log.warning("%s %d — %.0f초 뒤 다시 시도 (%d/%d)",
                        host, response.status_code, retry_after, attempt, max_retries)
            time.sleep(retry_after)
            wait *= 2
            continue
        response.raise_for_status()
    raise RuntimeError(f"{host} 요청이 계속 실패했습니다. 잠시 뒤 다시 시도해 주세요.")


def get_json(url: str, params: dict | None = None):
    return get(url, params).json()
