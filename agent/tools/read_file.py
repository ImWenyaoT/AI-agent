from pathlib import Path

from ._registry import _params, tool


# _params 里的 path 是给模型的字段说明，函数签名里的 path 接收实际路径。
@tool("read_file", "读取一个 UTF-8 文本文件。", _params(path="文件路径"))
def read_file(path: str) -> str:
    file_path = Path(path)
    return file_path.read_text(encoding="utf-8")
