"""这个文件负责运行 Agent。先从文件底部的 main() 读起，再进入 run()。

main() --> 加载指令、读取任务 --> run()
                                  |
                                  v
           +------------------> 请求模型
           |                      |
           |                有工具调用？
           |                 |       |
           |               有         无 --> 返回回复
           |               |
           +-- 记录结果 <-- 执行工具

先跟着 input_items 看一轮。遇到 execute() 时，再跳到 tools/_registry.py。
"""

import os
import sys
from pathlib import Path
from typing import cast

from openai import OpenAI
from openai.types.responses import ResponseInputParam
from tools import execute, get_schemas

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com"
)
MODEL = "deepseek-flash"
MAX_ROUNDS = 20  # 限制每个任务请求模型的次数，避免工具循环一直继续。


def run(task: str, input_items: ResponseInputParam) -> str:
    input_items.append({"role": "user", "content": task})
    tool_schemas = get_schemas()
    for round_number in range(1, MAX_ROUNDS + 1):
        # 1. 请求模型，记下这一轮的回复。
        response = client.responses.create(
            model=MODEL, input=input_items, tools=tool_schemas
        )
        output_items = cast(ResponseInputParam, response.output)
        input_items.extend(output_items)

        tool_calls = []
        for item in response.output:
            if item.type == "function_call":
                tool_calls.append(item)
        if not tool_calls:
            return response.output_text

        # 2. 模型只给出工具名和参数，Python 在本地执行对应的函数。
        for tool_call in tool_calls:
            name = tool_call.name
            arguments = tool_call.arguments
            preview = arguments[:80]
            print(f"[第 {round_number} 轮] {name}({preview})")
            result = execute(name, arguments)
            # 3. 按 call_id 记录结果，下次请求时发回模型。
            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": result,
                }
            )

    return f"（达到 {MAX_ROUNDS} 轮上限，已停止）"


def main() -> None:
    instructions_path = Path(__file__).with_name("instructions.md")
    instructions = instructions_path.read_text(encoding="utf-8")
    input_items: ResponseInputParam = [
        {"role": "system", "content": instructions.strip()}
    ]

    if len(sys.argv) >= 2:
        reply = run(sys.argv[1], input_items)
        print(reply)
        return

    while True:
        try:
            user_input = input("你> ")
        except EOFError, KeyboardInterrupt:
            print()
            return
        task = user_input.strip()
        if task.lower() in {"exit", "quit"}:
            return
        if task:
            reply = run(task, input_items)
            print(reply)


if __name__ == "__main__":
    main()
