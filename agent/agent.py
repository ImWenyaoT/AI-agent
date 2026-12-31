# 阅读顺序可以从文件末尾的命令行入口跳到 run()，遇到工具调用再回来看工具实现。
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import cast

from openai import OpenAI
from openai.types.responses import FunctionToolParam, ResponseInputParam

MAX_ROUNDS = 20  # 最多请求模型 20 次，每轮可以执行多个工具。


def read_file(path: str) -> str:
    # with 会在离开代码块时关闭文件，read() 一次读出全部内容。
    with open(file=path, encoding="utf-8") as f:
        return f.read()


def write_file(path: str, content: str) -> str:
    # w 模式会覆盖已有内容，文件不存在时则创建文件。
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"已写入 {path}（{len(content)} 字符）"


def run_shell(command: str) -> str:
    # strip() 去掉首尾空白，lower() 转成小写，所以「 Y 」也会被识别为 y。
    if input(f"\n[需要确认] 执行命令：{command}\n允许？(y/n) ").strip().lower() != "y":
        return "用户拒绝执行该命令"
    # subprocess.run() 等待它启动的子进程结束。shell=True 让 shell 解释这条命令。
    try:
        completed = subprocess.run(
            command, check=False, shell=True, capture_output=True, text=True, timeout=60
        )
    except subprocess.TimeoutExpired:
        # 超时会抛出这个异常，直接返回一条可读的工具结果。
        return "命令超时（60 秒）"
    # 标准输出和标准错误可以同时存在。check=False 时，非零退出码也会返回结果。
    # 先拼接两路输出，再用 [-4000:] 取末尾。空字符串时用 or 右边的提示。
    return (completed.stdout + completed.stderr)[-4000:] or "(无输出)"


# 根据模型给出的工具名，找到本地要执行的 Python 函数。
TOOL_FUNCTIONS = {
    "read_file": read_file,
    "write_file": write_file,
    "run_shell": run_shell,
}


def _define_tool(
    name: str, description: str, parameter_descriptions: dict[str, str]
) -> FunctionToolParam:
    # items() 每次给出一对参数名和描述，例如 path 和「文件路径」。
    # 循环把每一对都写入 properties 字典，供下面的 parameters 使用。
    properties = {}
    for param_name, param_desc in parameter_descriptions.items():
        properties[param_name] = {"type": "string", "description": param_desc}

    return {
        # function 是工具说明的类型，告诉模型这里提供了一个可调用的函数。
        "type": "function",
        "name": name,
        "description": description,
        # object 描述整包参数，例如 {"path": "pyproject.toml"}。
        # properties 里的 string 描述单个字段，required 从字典中取出必填字段名。
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(parameter_descriptions),
            "additionalProperties": False,
        },
        "strict": True,
    }


# TOOLS 发给模型作为使用说明，TOOL_FUNCTIONS 留在本地供执行时查找。
TOOLS = [
    _define_tool("read_file", "读取文件内容", {"path": "文件路径"}),
    _define_tool(
        "write_file",
        "写入文件（覆盖）",
        {"path": "文件路径", "content": "完整文件内容"},
    ),
    _define_tool("run_shell", "执行 shell 命令并返回输出", {"command": "要执行的命令"}),
]


def run(task: str) -> None:
    # openai 是 API 客户端 SDK。下面的 run() 自己负责请求模型、执行工具和回传结果。
    if os.environ.get("AGENT_PROVIDER", "deepseek") == "deepseek":
        client = OpenAI(
            api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com"
        )
        model = "deepseek-flash"
    else:
        client = OpenAI()
        model = "gpt-6-luna"

    # 从代码旁边加载指令，使用任意工作目录运行时都能找到文件。
    instructions = (
        Path(__file__).with_name("instructions.md").read_text(encoding="utf-8").strip()
    )
    # 对话记录从系统指令和用户任务开始。
    input_items: ResponseInputParam = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": task},
    ]
    for round_number in range(1, MAX_ROUNDS + 1):
        # 1. 请求模型。没有工具调用时，显示本轮回复并退出。
        response = client.responses.create(model=model, input=input_items, tools=TOOLS)
        # response.output 由 SDK 从服务器回复解析而来。
        # function_call 是 Responses API 给工具请求的类型标签。
        tool_calls = [item for item in response.output if item.type == "function_call"]
        if not tool_calls:
            print(f"\n[第 {round_number} 轮，模型回复]\n{response.output_text}")
            return

        # 2. 保留模型的全部输出，包括原始工具请求，再逐个执行请求。
        # cast 只给类型检查器提供提示，运行时直接把这些输出项加入记录。
        input_items.extend(cast(ResponseInputParam, response.output))
        for tool_call in tool_calls:
            name = tool_call.name
            print(f"[第 {round_number} 轮] {name}({tool_call.arguments[:80]})")
            try:
                # arguments 原本是 JSON 字符串。解析后，** 会按字段名传入参数。
                # 例如 {"path": "pyproject.toml"} 展开为 read_file(path="pyproject.toml")。
                tool_arguments = json.loads(tool_call.arguments)
                tool_function = TOOL_FUNCTIONS[name]
                result = tool_function(**tool_arguments)
            except Exception as error:  # noqa: BLE001
                # 把异常作为工具结果回传，让模型决定怎么继续。
                result = f"工具执行出错：{type(error).__name__}: {error}"
            # 3. function_call_output 是工具的执行结果，call_id 对应原请求。
            # append() 只更新本地列表，下一次 responses.create() 才把它发给模型。
            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": result,
                }
            )

    print(f"\n[达到 {MAX_ROUNDS} 步上限，已停止]")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit('用法：uv run agent/agent.py "你的任务"')
    run(task=sys.argv[1])


if __name__ == "__main__":
    main()
