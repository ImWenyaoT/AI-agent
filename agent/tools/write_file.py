from pathlib import Path

from ._registry import string_parameters, tool


@tool(
    "write_file",
    "写入文件，覆盖已有内容，必要时创建父目录。",
    string_parameters(path="文件路径", content="完整文件内容"),
)
def write_file(path: str, content: str) -> str:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    return f"已写入 {path}（{len(content)} 字符）"
