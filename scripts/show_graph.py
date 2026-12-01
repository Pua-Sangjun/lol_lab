"""LangGraph 구조 출력 (검증 4.3 — retrieve · generate 두 노드 확인).

    python scripts/show_graph.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ragapp import rag  # noqa: E402

print(rag.graph().get_graph().draw_mermaid())
