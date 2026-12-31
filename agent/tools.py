"""这个文件负责注册和执行工具。先找 read_file，再顺着它的装饰器看。

@tool(...) --> TOOLS[工具名]
                 |
                 +-- 工具说明 --> get_schemas() --> 模型
                 |
                 +-- Python 函数 <-- execute() <-- 模型发来的工具名和参数

看完注册，再跳到文件末尾的 execute()，看一次工具调用怎样变成一条结果。
"""

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from openai.types.responses import FunctionToolParam

MAX_OUTPUT = 8000


class RegisteredTool(TypedDict):
    schema: FunctionToolParam
    function: Callable[..., str]


# 一份注册表同时保存给模型的说明和本地实现。
TOOLS: dict[str, RegisteredTool] = {}


def tool(name: str, description: str, parameters: dict[str, object]):
    # @tool(...) 分两步：先拿到 register，再把下面定义的函数交给它。
    # 例如 register(read_file) 只登记函数，实际文件路径等模型调用时再传。
    def register(function: Callable[..., str]) -> Callable[..., str]:
        TOOLS[name] = {
            "schema": {
                "type": "function",
                "name": name,
                "description": description,
                "parameters": parameters,
                "strict": True,
            },
            # 用工具名关联本地函数。工具名和 Python 函数名可以不同。
            "function": function,
        }
        return function

    return register


def get_schemas() -> list[FunctionToolParam]:
    # 请求模型时只发 schema。本地执行时再按工具名查找函数。
    return [entry["schema"] for entry in TOOLS.values()]


def _params(**descriptions: str) -> dict[str, object]:
    properties = {}
    for name, description in descriptions.items():
        properties[name] = {"type": "string", "description": description}
    return {
        "type": "object",
        "properties": properties,
        "required": list(descriptions),
        "additionalProperties": False,
    }


@tool("list_dir", "列出目录中的文件和子目录。", _params(path="目录路径，当前目录写 ."))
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


# _params 里的 path 是给模型的字段说明，函数签名里的 path 接收实际路径。
@tool("read_file", "读取一个 UTF-8 文本文件。", _params(path="文件路径"))
def read_file(path: str) -> str:
    file_path = Path(path)
    return file_path.read_text(encoding="utf-8")


@tool(
    "write_file",
    "写入文件，覆盖已有内容，必要时创建父目录。",
    _params(path="文件路径", content="完整文件内容"),
)
def write_file(path: str, content: str) -> str:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    return f"已写入 {path}（{len(content)} 字符）"


@tool(
    "run_shell",
    "经用户确认后执行 Shell 命令，返回退出码和输出。",
    _params(command="要执行的命令"),
)
def run_shell(command: str) -> str:
    answer = input(f"\n[需要确认] 执行命令：{command}\n允许？(y/n) ")
    confirmation = answer.strip().lower()
    if confirmation != "y":
        return "用户拒绝执行该命令"

    completed = subprocess.run(
        command,
        check=False,
        shell=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = completed.stdout + completed.stderr
    display_output = output or "(无输出)"
    return f"[退出码 {completed.returncode}]\n{display_output}"


@tool(
    "fetch_url",
    "获取 HTTP 或 HTTPS 网页或接口的文本内容。",
    _params(url="完整的 HTTP 或 HTTPS URL"),
)
def fetch_url(url: str) -> str:
    address = urlsplit(url)
    if address.scheme not in {"http", "https"} or not address.hostname:
        raise ValueError("请提供完整的 HTTP 或 HTTPS URL。")
    request = Request(url, headers={"User-Agent": "ai-agent"})
    with urlopen(request, timeout=15) as response:
        # 只取返回给模型所需的内容，避免下载整份大响应。
        data = response.read(MAX_OUTPUT * 4 + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    return data.decode(encoding, errors="replace")


def execute(name: str, arguments_json: str) -> str:
    entry = TOOLS.get(name)
    if entry is None:
        return f"工具不存在：{name}。可用工具：{', '.join(TOOLS)}"

    try:
        arguments = json.loads(arguments_json)
        function = entry["function"]
        # 例如 {"path": "notes.txt"} 展开为 read_file(path="notes.txt")。
        # 参数名要和函数签名对上，否则 Python 会在调用时抛出 TypeError。
        result = function(**arguments)
    except Exception as error:  # noqa: BLE001
        # 参数和执行错误都作为工具结果回传，让模型决定是否调整。
        result = f"工具执行出错：{type(error).__name__}：{error}"

    if len(result) > MAX_OUTPUT:
        suffix = f"\n…（已截断，原结果共 {len(result)} 字符）"
        return result[: MAX_OUTPUT - len(suffix)] + suffix
    return result
