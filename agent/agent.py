"""运行 Agent 会话。先读文件末尾的 main()，再到 run_turn() 跟一次用户任务。

main()
  -> 加载指令，创建本次会话的权限管理器
  -> run_turn()
       -> 请求模型
          |-- 没有工具请求：返回回复
          `-- 有工具请求：handle_tool_call()
                -> 解析参数，检查权限
                -> 执行工具，或返回拒绝原因
                -> 按 call_id 记下结果，再请求模型

想看权限怎么判，读 lib/approval.py。
想看历史怎样缩短和恢复，读 lib/compact.py 和 lib/session.py。
"""

import json
import os
import sys
from pathlib import Path
from typing import cast

from lib import skills, workspace
from lib.approval import PermissionManager
from lib.compact import (
    AUTO_COMPACT_TOKEN_LIMIT,
    TOOL_OUTPUT_CLEANUP_TOKEN_LIMIT,
    clear_old_tool_outputs,
    compact_history,
    truncate_tool_output,
)
from lib.session import default_session_path, load_session, save_session
from openai import OpenAI
from openai.types.responses import ResponseFunctionToolCall, ResponseInputParam
from tools import execute, get_approval, get_tools

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com"
)
MODEL = "deepseek-flash"
MAX_MODEL_REQUESTS_PER_TURN = 20
MAX_PROJECT_DOC_CHARS = 3_000
last_input_tokens = 0  # 这一进程里，上次请求由服务端报告的输入 token 数。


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


def run_turn(
    task: str, input_items: ResponseInputParam, permission_manager: PermissionManager
) -> str:
    global last_input_tokens

    input_items.append({"role": "user", "content": task})
    tools = get_tools()

    for request_number in range(1, MAX_MODEL_REQUESTS_PER_TURN + 1):
        # 用上一次主循环响应报告的输入 token 数决定是否缩短历史。
        if last_input_tokens > AUTO_COMPACT_TOKEN_LIMIT:
            if not compact_history(client, MODEL, input_items):
                clear_old_tool_outputs(input_items)
        elif last_input_tokens > TOOL_OUTPUT_CLEANUP_TOKEN_LIMIT:
            clear_old_tool_outputs(input_items)

        # 1. 保留完整的响应输出，下一次请求还要带上原始工具调用。
        response = client.responses.create(model=MODEL, input=input_items, tools=tools)

        if response.usage is not None:
            last_input_tokens = response.usage.input_tokens
            print(f"[input_tokens={last_input_tokens}]")

        # SDK 对象转成普通字典，方便清理和保存历史。
        output_items = [
            item.model_dump(mode="json", by_alias=True, exclude_none=True)
            for item in response.output
        ]
        input_items.extend(cast(ResponseInputParam, output_items))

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
            print(f"[模型请求 {request_number}] {name!r}({preview!r})")
            tool_output = handle_tool_call(tool_call, permission_manager)

            # 3. 成功、拒绝和参数错误都要回传，否则原 call_id 会缺少结果。
            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": truncate_tool_output(tool_output),
                }
            )

    return f"（达到本回合的模型请求上限（{MAX_MODEL_REQUESTS_PER_TURN} 次），已停止）"


def build_instructions() -> str:
    """项目说明常驻上下文，技能正文按需加载。"""
    instructions_path = Path(__file__).with_name("instructions") / "system.md"
    instructions = instructions_path.read_text(encoding="utf-8")
    sections = [instructions.strip()]

    project_doc = workspace.resolve_in_workspace("AGENTS.md")
    if project_doc and project_doc.is_file():
        notes = project_doc.read_text(encoding="utf-8")[:MAX_PROJECT_DOC_CHARS]
        sections.append(f"## 项目说明（来自 AGENTS.md）\n{notes}")

    catalog = skills.render_available_skills()
    if catalog:
        sections.append(catalog)
    return "\n\n".join(sections)


def main() -> None:
    initial_items: ResponseInputParam = [
        {"role": "system", "content": build_instructions()}
    ]

    # 整个会话共用同一个 PermissionManager。“本次会话一直允许”记在它身上。
    permission_manager = PermissionManager()

    if len(sys.argv) >= 2:
        reply = run_turn(sys.argv[1], initial_items, permission_manager)
        print(reply)
        return

    try:
        session_path = default_session_path()
        history = load_session(session_path)
    except (OSError, ValueError) as error:
        sys.exit(f"无法加载会话：{error}")

    input_items = initial_items + history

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
            reply = run_turn(task, input_items, permission_manager)
            print(reply)

            try:
                save_session(session_path, input_items[1:])
            except OSError as error:
                print(f"无法保存会话：{error}", file=sys.stderr)


if __name__ == "__main__":
    main()
