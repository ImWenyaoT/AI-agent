"""运行 Agent 会话。先读文件末尾的 main()，再到 run() 跟一轮。

main()
  -> 加载指令，创建本次会话的权限管理器
  -> run()
       -> 请求模型
          |-- 没有工具请求：返回回复
          `-- 有工具请求：handle_tool_call()
                -> 解析参数，检查权限
                -> 执行工具，或返回拒绝原因
                -> 按 call_id 记下结果，再请求模型

想看权限怎么判，读 lib/approval.py。
想看工具怎么按名字执行，读 lib/registry.py。
"""

import json
import os
import sys
from pathlib import Path
from typing import cast

from lib.approval import PermissionManager
from openai import OpenAI
from openai.types.responses import ResponseFunctionToolCall, ResponseInputParam
from tools import execute, get_approval, get_schemas

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com"
)
MODEL = "deepseek-flash"
MAX_ROUNDS = 20  # 限制每个任务请求模型的次数，避免工具循环一直继续。


def handle_tool_call(
    call: ResponseFunctionToolCall, permission_manager: PermissionManager
) -> str:
    """解析参数，检查权限，再执行工具。无论通过还是拒绝，都返回字符串。"""
    try:
        arguments = json.loads(call.arguments or "{}")
    except json.JSONDecodeError:
        return "工具出错：参数不是合法的 JSON。"

    if not isinstance(arguments, dict):
        return "工具出错：参数必须是 JSON 对象。"
    if any(not isinstance(value, str) for value in arguments.values()):
        return "工具出错：参数值必须是字符串。"

    approval = get_approval(call.name)
    try:
        decision = permission_manager.check(call.name, arguments, approval)
    except (EOFError, OSError, RuntimeError, ValueError) as error:
        return f"[权限拒绝] 无法完成权限检查：{error}"
    if not decision.allowed:
        return f"[权限拒绝] {decision.reason}"
    return execute(call.name, arguments)


def run(
    task: str, input_items: ResponseInputParam, permission_manager: PermissionManager
) -> str:
    input_items.append({"role": "user", "content": task})
    tool_schemas = get_schemas()
    for round_number in range(1, MAX_ROUNDS + 1):
        # 1. 保留完整回复，下一轮还要带上原始工具请求。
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

        # 2. 每条请求独立检查权限，允许后才执行对应函数。
        for tool_call in tool_calls:
            name = tool_call.name
            arguments = tool_call.arguments
            preview = arguments[:80]
            print(f"[第 {round_number} 轮] {name!r}({preview!r})")
            result = handle_tool_call(tool_call, permission_manager)
            # 3. 成功、拒绝和参数错误都要回传，否则原 call_id 会缺少结果。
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

    # 整个会话共用同一个 PermissionManager。“本次会话一直允许”记在它身上。
    permission_manager = PermissionManager()

    if len(sys.argv) >= 2:
        reply = run(sys.argv[1], input_items, permission_manager)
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
            reply = run(task, input_items, permission_manager)
            print(reply)


if __name__ == "__main__":
    main()
