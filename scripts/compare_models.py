"""GMS 채팅 모델 비교 — 같은 RAG 작업을 모델만 바꿔 실행한다 (크레딧 대비 품질 · 속도).

    python scripts/compare_models.py gpt-5.4-nano gpt-6-luna …   # → docs/model_compare_results.json

모델마다 별도 프로세스(CHAT_MODEL만 바꿈)에서 실행한다. 문서는 미리 모아 둔 것을 쓰고, 프롬프트 1 결과도 캐시를 쓰므로
답변 생성(프롬프트 3) · 후속 질문 바꿔 쓰기 · 조건 탐색 선별처럼 모델이 직접 하는 일만 비교된다.
"""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHILD = r'''
import json, sys, time
sys.path.insert(0, "scripts")
from compare_rag import CASES, has_all
from ragapp import features, domain
from ragapp.config import settings
out = {"model": settings.chat_model, "cases": [], "errors": 0}
for item_id, question, keys, truth in CASES:
    t = time.time()
    try:
        r = features.answer(item_id, question, [])
        out["cases"].append({"q": question, "ok": has_all(r["answer"], keys), "cited": len(r["cited"]),
                             "sec": round(time.time() - t, 1), "answer": r["answer"][:400]})
    except Exception as e:
        out["errors"] += 1
        out["cases"].append({"q": question, "ok": False, "cited": 0, "sec": round(time.time() - t, 1), "answer": f"오류: {e}"[:200]})
# 후속 질문: 이전 대화에서 26.21을 말했을 때 '그 전 패치'를 26.21 이전으로 이해하는지
history = [{"role": "user", "content": "최근 패치에서 징크스는 뭐가 바뀌었어?"},
           {"role": "assistant", "content": "26.21 패치에서 징크스는 공격력 레벨당 3.25 ⇒ 3, 체력 630 ⇒ 610으로 바뀌었습니다."}]
t = time.time()
r = features.answer("Jinx", "그럼 그 전 패치에서는?", history)
out["followup"] = {"ok": "26.4" in r["answer"] and "4.2" in r["answer"], "sec": round(time.time() - t, 1),
                   "rewritten": r.get("question"), "answer": r["answer"][:300]}
# 조건 탐색(설명형 조건 → LLM 선별)
t = time.time()
found = features.explore("얼음 관련 스킬을 쓰는 챔피언")
names = [x["name"] for x in found["results"]]
expect = {"리산드라", "애니비아", "세주아니", "애쉬", "누누와 윌럼프"}
out["explore"] = {"names": names, "hit": len(expect & set(names)), "extra": len(set(names) - expect), "sec": round(time.time() - t, 1)}
print("RESULT " + json.dumps(out, ensure_ascii=False))
'''


def main() -> None:
    models = sys.argv[1:] or ["gpt-5.4-nano"]
    results = []
    for model in models:
        print(f"· {model}", flush=True)
        proc = subprocess.run([sys.executable, "-c", CHILD], cwd=ROOT, capture_output=True, text=True,
                              env={**os.environ, "CHAT_MODEL": model, "PYTHONPATH": str(ROOT)}, timeout=1200)
        line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), None)
        if not line:
            print("    실패:", proc.stderr[-300:], flush=True)
            continue
        r = json.loads(line[7:])
        results.append(r)
        acc = sum(c["ok"] for c in r["cases"])
        avg = sum(c["sec"] for c in r["cases"]) / len(r["cases"])
        print(f"    답변 정확 {acc}/{len(r['cases'])} · 평균 {avg:.1f}초 · 오류 {r['errors']} · 후속 질문 {'O' if r['followup']['ok'] else 'X'}"
              f" · 얼음 탐색 {r['explore']['hit']}/5 (그 밖 {r['explore']['extra']}명)", flush=True)
    out = ROOT / "docs" / "model_compare_results.json"
    out.write_text(json.dumps({"date": date.today().isoformat(), "results": results}, ensure_ascii=False, indent=1))
    print(f"저장: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
