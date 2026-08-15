"""把 packages/* 与 apps/* 的部署单元目录加入 sys.path。

模块化单体（方案 §5.2）：一个仓库、共享领域模型（packages/domain）、
三个隔离部署单元（apps/api、apps/worker、apps/paper_gateway）。
demo 阶段单进程运行，生产拆分时各单元只需保留自己的目录。

用法：任何入口（api / worker / demo / tests）先 `import bootstrap`。
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent

_PATHS = [
    REPO_ROOT,
    REPO_ROOT / "packages" / "domain",
    REPO_ROOT / "packages" / "connectors",
    REPO_ROOT / "packages" / "skills",
    REPO_ROOT / "apps" / "api",
    REPO_ROOT / "apps" / "worker",
    REPO_ROOT / "apps" / "paper_gateway",
]

for p in _PATHS:
    s = str(p)
    if s not in sys.path:
        sys.path.insert(0, s)
