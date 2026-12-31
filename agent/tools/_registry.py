"""定义工具如何登记、查找和执行。"""

import json
from collections.abc import Callable
from typing import TypedDict

from openai.types.responses import FunctionToolParam

MAX_OUTPUT = 8000


class RegisteredTool(TypedDict):
    schema: FunctionToolParam
    function: Callable[..., str]


# 每条记录同时保存工具说明和本地函数。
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


def string_parameters(**descriptions: str) -> dict[str, object]:
    properties = {}
    for name, description in descriptions.items():
        properties[name] = {"type": "string", "description": description}
    return {
        "type": "object",
        "properties": properties,
        "required": list(descriptions),
        "additionalProperties": False,
    }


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
        # 例如文件不存在时，把错误交回模型，由它决定是否换个路径再试。
        result = f"工具执行出错：{type(error).__name__}：{error}"

    # 截断发给模型的结果，并附上提示，让模型知道后面还有内容。
    if len(result) > MAX_OUTPUT:
        suffix = f"\n…（已截断，原结果共 {len(result)} 字符）"
        return result[: MAX_OUTPUT - len(suffix)] + suffix
    return result
