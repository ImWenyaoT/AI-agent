from pathlib import Path

from ._registry import string_parameters, tool


@tool(
    "list_dir",
    "列出目录中的文件和子目录。",
    string_parameters(path="目录路径，当前目录写 ."),
)
def list_dir(path: str) -> str:
    directory = Path(path)
    names = []
    for entry in directory.iterdir():
        name = entry.name
        if entry.is_dir():
            name += "/"
        names.append(name)

    names.sort()
    return "\n".join(names) or "(空目录)"
