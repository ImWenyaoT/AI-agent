"""控制每次请求发给模型的历史。按截断、清理、摘要的顺序阅读。"""

import json
from pathlib import Path
from typing import cast

from openai import OpenAI
from openai.types.responses import ResponseInputParam
from openai.types.responses.response_input_param import FunctionCallOutput

from lib.skills import SKILL_MARK

MAX_TOOL_OUTPUT_CHARS = 4_000
KEEP_RECENT_TOOL_OUTPUTS = 3
KEEP_LAST_USER_TURNS = 2
TOOL_OUTPUT_CLEANUP_TOKEN_LIMIT = 16_000
AUTO_COMPACT_TOKEN_LIMIT = 24_000
PLACEHOLDER = "[旧工具结果已清理，如需要请重新调用工具]"


def truncate_tool_output(text: str) -> str:
    """保留长输出的头尾，让模型同时看到开头和末尾诊断。"""
    if len(text) <= MAX_TOOL_OUTPUT_CHARS:
        return text

    marker = f"\n…（中间已省略，原结果共 {len(text)} 字符）…\n"
    available = MAX_TOOL_OUTPUT_CHARS - len(marker)
    head_length = available // 2
    tail_length = available - head_length
    return text[:head_length] + marker + text[-tail_length:]


def clear_old_tool_outputs(input_items: ResponseInputParam) -> None:
    """只替换旧结果的文本，保留原工具请求和 call_id。"""
    in_pending_batch = True
    output_count = 0
    for item in reversed(input_items):
        if item.get("type") != "function_call_output":
            in_pending_batch = False
            continue

        tool_output = cast(FunctionCallOutput, item)
        output = tool_output["output"]
        if isinstance(output, str) and output.startswith(SKILL_MARK):
            continue

        # 末尾整批输出还没发给模型。它们也计入最近要保留的条数。
        output_count += 1
        if in_pending_batch or output_count <= KEEP_RECENT_TOOL_OUTPUTS:
            continue

        tool_output["output"] = PLACEHOLDER


def compact_history(
    client: OpenAI, model: str, input_items: ResponseInputParam
) -> bool:
    """摘要旧回合。没有可压缩的完整回合时返回 False。"""

    # LeetCode 19 对应定位倒数第 K 个元素。这里从后往前数用户消息，找到切点。
    # https://leetcode.cn/problems/remove-nth-node-from-end-of-list/
    # 再往前找到一条用户消息，才能确认有旧回合可压缩。
    user_turn_count = 0
    cut = 0
    for index in reversed(range(len(input_items))):
        if input_items[index].get("role") != "user":
            continue

        user_turn_count += 1
        if user_turn_count == KEEP_LAST_USER_TURNS:
            cut = index
        elif user_turn_count > KEEP_LAST_USER_TURNS:
            break

    if user_turn_count <= KEEP_LAST_USER_TURNS:
        return False

    instructions: ResponseInputParam = []
    if input_items[0].get("role") == "system":
        instructions.append(input_items[0])

    older_items = input_items[len(instructions) : cut]
    summary_items = [item for item in older_items if item.get("type") != "reasoning"]
    transcript = json.dumps(summary_items, ensure_ascii=False)

    summary_path = Path(__file__).resolve().parents[1] / "instructions" / "summary.md"
    summary_prompt = summary_path.read_text(encoding="utf-8").strip()
    response = client.responses.create(
        model=model,
        instructions=summary_prompt,
        input=transcript,
    )

    summary = response.output_text.strip()
    if not summary:
        return False

    recent_items = input_items[cut:]
    input_items[:] = [
        *instructions,
        {"role": "assistant", "content": f"[此前对话摘要]\n{summary}"},
        *recent_items,
    ]
    return True
