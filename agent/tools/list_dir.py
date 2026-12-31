from lib.approval import Approval
from lib.registry import string_parameters, tool
from lib.workspace import resolve_in_workspace


@tool(
    "list_dir",
    "列出目录中的文件和子目录。",
    string_parameters(path="目录路径，当前目录写 ."),
    approval=Approval.NEVER,
)
def list_dir(path: str) -> str:
    directory = resolve_in_workspace(path)
    if directory is None:
        return "[权限拒绝] 路径在工作区之外。"

    names = []
    for entry in directory.iterdir():
        name = entry.name
        if entry.is_dir():
            name += "/"
        names.append(name)
    names.sort()
    return "\n".join(names) or "(空目录)"
