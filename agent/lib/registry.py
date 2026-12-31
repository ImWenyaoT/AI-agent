"""登记工具、提供说明书，并按名称执行。

从 @tool(...) 看工具如何入表，再看 get_schemas() 和 execute() 如何使用同一条记录。
"""

from collections.abc import Callable
from typing import TypedDict

from openai.types.responses import FunctionToolParam

from lib.approval import Approval

MAX_OUTPUT = 8000


class RegisteredTool(TypedDict):
    schema: FunctionToolParam
    function: Callable[..., str]
    approval: Approval


# 每条记录同时保存工具说明、本地函数和审批声明。
TOOLS: dict[str, RegisteredTool] = {}


def tool(
    name: str,
    description: str,
    parameters: dict[str, object],
    *,
    approval: Approval = Approval.ALWAYS,
):
    """返回登记函数，并为未声明审批方式的工具保留每次确认。"""

    # Python 把装饰器下方的函数交给 register()，实际参数在模型调用时传入。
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
            "approval": approval,
        }
        return function

    return register


def get_schemas() -> list[FunctionToolParam]:
    # 模型只收到 schema，函数和审批方式留在本地，由调用入口使用。
    return [entry["schema"] for entry in TOOLS.values()]


def get_approval(name: str) -> Approval:
    entry = TOOLS.get(name)
    if entry is None:
        # 未登记的名字也遵循默认审批规则。
        return Approval.ALWAYS
    return entry["approval"]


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


def execute(name: str, arguments: dict[str, str]) -> str:
    entry = TOOLS.get(name)
    if entry is None:
        return f"工具不存在：{name}。可用工具：{', '.join(TOOLS)}"

    try:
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
