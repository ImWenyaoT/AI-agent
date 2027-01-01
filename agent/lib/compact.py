"""控制每次请求发给模型的历史。按截断、清理、摘要的顺序阅读。"""

import json
from pathlib import Path
from typing import cast

from openai import OpenAI
from openai.types.responses import ResponseInputParam
from openai.types.responses.response_input_param import FunctionCallOutput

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
    tool_outputs = [
        cast(FunctionCallOutput, item)
        for item in input_items
        if item.get("type") == "function_call_output"
    ]

    # 末尾连续的工具输出还没发给模型，整批都要保留。
    pending_count = 0
    for pending in reversed(input_items):
        if pending.get("type") != "function_call_output":
            break
        pending_count += 1

    keep = max(KEEP_RECENT_TOOL_OUTPUTS, pending_count)
    for item in tool_outputs[:-keep]:
        item["output"] = PLACEHOLDER


def compact_history(
    client: OpenAI, model: str, input_items: ResponseInputParam
) -> bool:
    """摘要旧回合。没有可压缩的完整回合时返回 False。"""
    user_turn_starts = [
        index for index, item in enumerate(input_items) if item.get("role") == "user"
    ]
    if len(user_turn_starts) <= KEEP_LAST_USER_TURNS:
        return False

    # 从用户消息处切开，让保留的工具调用和工具输出留在同一个用户回合。
    cut = user_turn_starts[-KEEP_LAST_USER_TURNS]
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
