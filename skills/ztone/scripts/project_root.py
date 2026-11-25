"""Resolve the project independently of where ztone is installed."""
from pathlib import Path
from typing import Optional

DOC_DIR = ".ztone"


def find_root(explicit: Optional[str]) -> Path:
    if explicit is not None:
        root = Path(explicit).expanduser().resolve()
        if (root / DOC_DIR).is_dir():
            return root
        raise ValueError(f"项目根目录缺少 {DOC_DIR}：{root}")

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / DOC_DIR).is_dir():
            return candidate
    raise ValueError(f"从 {cwd} 向上找不到 {DOC_DIR}，请用 --root 指定项目根目录")
