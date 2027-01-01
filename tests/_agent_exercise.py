"""把教程的练习跑成离线测试。只模拟模型，本地工具仍实际执行。"""

import json
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openai.types.responses import ResponseFunctionToolCall

AGENT_PATH = Path(__file__).resolve().parents[1] / "agent" / "agent.py"


def tool_request(tool_name: str, **arguments: str) -> SimpleNamespace:
    call = ResponseFunctionToolCall(
        type="function_call",
        name=tool_name,
        arguments=json.dumps(arguments),
        call_id=f"call_{tool_name}",
    )
    return SimpleNamespace(output=[call], usage=None)


def model_reply(text: str) -> SimpleNamespace:
    return SimpleNamespace(output=[], output_text=text, usage=None)


def patch_workspace(path: Path):
    """把本次测试的文件工具和命令都指向临时工作区。"""
    return patch("lib.workspace.WORKSPACE", path.resolve())


class AgentExerciseCase(unittest.TestCase):
    def run_exercise(
        self, task: str, *responses: SimpleNamespace, interactive: bool = True
    ):
        # 每次模型请求都记一份快照。Agent 会继续往原列表里追加结果。
        requests = []
        scripted_responses = iter(responses)

        def create(*, input, **_options):
            requests.append(list(input))
            return next(scripted_responses)

        client = SimpleNamespace(responses=SimpleNamespace(create=create))
        module_path = [str(AGENT_PATH.parent), *sys.path]
        with (
            patch.object(sys, "path", module_path),
            patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test"}),
            patch("openai.OpenAI", return_value=client),
            patch("sys.stdin.isatty", return_value=interactive),
            redirect_stdout(StringIO()),
        ):
            agent = runpy.run_path(str(AGENT_PATH))
            with patch_workspace(Path.cwd()):
                permission_manager = agent["PermissionManager"]()
                reply = agent["run_turn"](task, [], permission_manager)

        self.assertEqual(len(requests), len(responses))
        return reply, requests
