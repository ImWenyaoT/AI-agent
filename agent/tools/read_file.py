from lib.approval import Approval
from lib.registry import string_parameters, tool
from lib.workspace import resolve_in_workspace


@tool(
    "read_file",
    "读取一个 UTF-8 文本文件。",
    string_parameters(path="文件路径"),
    approval=Approval.NEVER,
)
def read_file(path: str) -> str:
    file_path = resolve_in_workspace(path)
    if file_path is None:
        return "[权限拒绝] 路径在工作区之外。"
    # read_text() 将 CRLF 读成 LF，edit_file() 写回时会按文件格式处理。
    return file_path.read_text(encoding="utf-8")
