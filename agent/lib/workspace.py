"""解析文件工具的路径。审批和实际打开文件时都检查解析后的目标。

相对路径从 WORKSPACE 出发。先解析符号链接，再判断目标是否位于工作区。
"""

import os
from pathlib import Path

# 默认使用 Agent 启动时所在的目录。也可以设置 NAMI_WORKSPACE。
WORKSPACE = Path(os.environ.get("NAMI_WORKSPACE", os.getcwd())).resolve()


def resolve_in_workspace(path_text: str) -> Path | None:
    """得到真实路径。不在工作区内时返回 None。"""
    path = Path(path_text).expanduser()
    if not path.is_absolute():
        path = WORKSPACE / path
    resolved_path = path.resolve()
    if resolved_path.is_relative_to(WORKSPACE):
        return resolved_path
    return None
