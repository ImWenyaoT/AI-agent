"""第四章练习：验证上下文变短后，工具结果仍能匹配，重启后能接着聊。"""

import json
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from _agent_exercise import AGENT_PATH, patch_workspace, tool_request
from openai.types.responses import ResponseOutputMessage, ResponseOutputText


def assistant_reply(text: str, input_tokens: int) -> SimpleNamespace:
    message = ResponseOutputMessage(
        id="message_1",
        role="assistant",
        type="message",
        status="completed",
        content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
    )
    return SimpleNamespace(
        output=[message],
        output_text=text,
        usage=SimpleNamespace(input_tokens=input_tokens),
    )


class Lesson04Exercises(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(
            patch.object(sys, "path", [str(AGENT_PATH.parent), *sys.path])
        )
        self.compact = import_module("lib.compact")
        self.session = import_module("lib.session")

    def test_truncation_keeps_head_and_tail(self) -> None:
        source = "开头" + "x" * 10_000 + "末尾诊断"
        result = self.compact.truncate_tool_output(source)
        self.assertTrue(result.startswith("开头"))
        self.assertTrue(result.endswith("末尾诊断"))
        self.assertIn("省略", result)
        self.assertEqual(len(result), 4_000)
        self.assertEqual(self.compact.truncate_tool_output("短输出"), "短输出")

    def test_cleanup_keeps_all_outputs_from_the_latest_response(self) -> None:
        items = [{"type": "function_call_output", "call_id": "old", "output": "旧结果"}]
        for index in range(4):
            items.append({"type": "function_call", "call_id": str(index)})
        for index in range(4):
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": str(index),
                    "output": str(index),
                }
            )

        self.compact.clear_old_tool_outputs(items)
        self.assertEqual(items[0]["output"], self.compact.PLACEHOLDER)
        self.assertEqual([item["output"] for item in items[-4:]], ["0", "1", "2", "3"])

    def test_previous_usage_triggers_cleanup_in_next_request(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for index in range(4):
                (root / f"{index}.txt").write_text(f"内容 {index}", encoding="utf-8")

            responses = []
            for index in range(4):
                response = tool_request("read_file", path=f"{index}.txt")
                response.output[0].call_id = f"read_{index}"
                responses.append(response)
            responses[-1].usage = SimpleNamespace(input_tokens=17_000)
            responses.append(assistant_reply("读取结束。", 8_000))
            requests = []

            def create(**request):
                requests.append([dict(item) for item in request["input"]])
                return responses[len(requests) - 1]

            client = SimpleNamespace(responses=SimpleNamespace(create=create))
            with (
                patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test"}),
                patch("openai.OpenAI", return_value=client),
                patch_workspace(root),
                redirect_stdout(StringIO()),
            ):
                agent = runpy.run_path(str(AGENT_PATH))
                self.assertEqual(
                    agent["run_turn"](
                        "读取四个文件。",
                        [],
                        agent["PermissionManager"](),
                    ),
                    "读取结束。",
                )

        request_items = requests[-1]
        previous_items = requests[-2]
        previous_items[2]["output"] = self.compact.PLACEHOLDER
        self.assertEqual(request_items[:-2], previous_items)
        calls = [
            item["call_id"]
            for item in request_items
            if item.get("type") == "function_call"
        ]
        results = [
            item for item in request_items if item.get("type") == "function_call_output"
        ]
        self.assertEqual(calls, [item["call_id"] for item in results])
        self.assertEqual(results[0]["output"], self.compact.PLACEHOLDER)
        self.assertEqual(
            [item["output"] for item in results[1:]], ["内容 1", "内容 2", "内容 3"]
        )

    def test_compaction_keeps_recent_turns_and_call_ids(self) -> None:
        instructions = {"role": "system", "content": "当前指令"}
        older_turn = [{"role": "user", "content": "旧任务"}]
        recent_turns = [
            {"role": "user", "content": "读取文件"},
            {
                "type": "function_call",
                "name": "read_file",
                "arguments": '{"path":"notes.txt"}',
                "call_id": "read_notes",
            },
            {"type": "function_call_output", "call_id": "read_notes", "output": "正文"},
            {
                "type": "function_call",
                "name": "read_file",
                "arguments": '{"path":"draft.txt"}',
                "call_id": "read_draft",
            },
            {"type": "function_call_output", "call_id": "read_draft", "output": "草稿"},
            {"role": "assistant", "content": "已读取"},
            {"role": "user", "content": "继续"},
        ]
        input_items = [instructions, *older_turn, *recent_turns[:-1]]

        with (
            patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test"}),
            patch("openai.OpenAI") as client,
            redirect_stdout(StringIO()),
        ):
            create = client.return_value.responses.create
            create.side_effect = [
                assistant_reply("已完成旧任务。", 100),
                assistant_reply("继续执行。", 4_000),
            ]
            agent = runpy.run_path(str(AGENT_PATH))
            run_turn = agent["run_turn"]
            run_turn.__globals__["last_input_tokens"] = 25_000
            reply = run_turn("继续", input_items, agent["PermissionManager"]())

        self.assertEqual(reply, "继续执行。")
        summary_request = create.call_args_list[0].kwargs
        prompt_path = AGENT_PATH.parent / "instructions" / "summary.md"
        expected_prompt = prompt_path.read_text(encoding="utf-8").strip()
        self.assertEqual(summary_request["instructions"], expected_prompt)
        self.assertEqual(json.loads(summary_request["input"]), older_turn)
        self.assertIn("已完成旧任务。", input_items[1]["content"])
        self.assertEqual(input_items[2:-1], recent_turns)
        self.assertEqual(run_turn.__globals__["last_input_tokens"], 4_000)

        pending_calls = set()
        model_request = create.call_args_list[1].kwargs
        for item in model_request["input"]:
            if item.get("type") == "function_call":
                pending_calls.add(item["call_id"])
            elif item.get("type") == "function_call_output":
                self.assertIn(item["call_id"], pending_calls)
                pending_calls.remove(item["call_id"])
        self.assertFalse(pending_calls)

    def test_session_path_rejects_state_directory_inside_workspace(self) -> None:
        with (
            TemporaryDirectory() as folder,
            patch_workspace(Path(folder)),
            patch.dict("os.environ", {"NAMI_STATE_DIR": folder}),
            self.assertRaisesRegex(ValueError, "会话文件必须放在工作区之外"),
        ):
            self.session.default_session_path()

    def test_interactive_history_recovers_after_restart(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "workspace"
            workspace.mkdir()
            state_dir = root / "state"

            def launch_cli(question, reply):
                with (
                    patch.dict(
                        "os.environ",
                        {
                            "DEEPSEEK_API_KEY": "test",
                            "NAMI_STATE_DIR": str(state_dir),
                        },
                    ),
                    patch_workspace(workspace),
                    patch.object(sys, "argv", [str(AGENT_PATH)]),
                    patch("builtins.input", side_effect=[question, "quit"]),
                    patch("openai.OpenAI") as client,
                    redirect_stdout(StringIO()),
                ):
                    create = client.return_value.responses.create
                    create.return_value = assistant_reply(reply, 42)
                    runpy.run_path(str(AGENT_PATH), run_name="__main__")
                    create.assert_called_once()

            launch_cli("第一条消息", "第一条回复")
            launch_cli("第二条消息", "第二条回复")
            self.assertFalse((workspace / "sessions").exists())
            history = self.session.load_session(state_dir / "sessions" / "default.json")
            self.assertEqual(
                [item["role"] for item in history],
                ["user", "assistant", "user", "assistant"],
            )
            self.assertEqual(history[0]["content"], "第一条消息")
            self.assertEqual(history[1]["content"][0]["text"], "第一条回复")
