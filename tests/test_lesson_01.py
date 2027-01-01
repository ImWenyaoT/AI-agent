"""第一章练习：读取源码、运行斐波那契脚本、回传缺失文件错误。"""

import shlex
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from _agent_exercise import AGENT_PATH, AgentExerciseCase, model_reply, tool_request


class Lesson01Exercises(AgentExerciseCase):
    def test_reads_agent_source_before_replying(self):
        summary = "程序请求模型。程序执行工具。程序回传结果。"
        reply, requests = self.run_exercise(
            "读取 agent.py，用三句话总结。",
            tool_request("read_file", path=str(AGENT_PATH)),
            model_reply(summary),
        )

        result = requests[1][-1]
        self.assertEqual(result["type"], "function_call_output")
        self.assertEqual(result["call_id"], "call_read_file")
        source = AGENT_PATH.read_text(encoding="utf-8")
        self.assertTrue(result["output"].startswith(source.splitlines()[0]))
        self.assertTrue(result["output"].endswith(source[-64:]))
        self.assertEqual(reply, summary)

    def test_writes_fibonacci_and_runs_it(self):
        source = (
            "def fib(n):\n"
            "    a, b = 0, 1\n"
            "    for _ in range(n):\n"
            "        a, b = b, a + b\n"
            "    return a\n\n"
            "assert fib(10) == 55\n"
            "print(fib(10))\n"
        )
        command = f"{shlex.quote(sys.executable)} fib.py"

        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", return_value="y") as confirm,
        ):
            _, requests = self.run_exercise(
                "写 fib.py，运行测试并验证 fib(10)。",
                tool_request("write_file", path="fib.py", content=source),
                tool_request("run_shell", command=command),
                model_reply("已验证 fib(10) 等于 55。"),
            )
            self.assertEqual(Path("fib.py").read_text(encoding="utf-8"), source)
            self.assertEqual(confirm.call_count, 2)

        self.assertEqual(requests[1][-1]["call_id"], "call_write_file")
        self.assertEqual(requests[2][-1]["call_id"], "call_run_shell")
        self.assertEqual(requests[2][-1]["output"], "[退出码 0]\n55\n")

    def test_returns_missing_file_error(self):
        with TemporaryDirectory() as folder, chdir(folder):
            reply, requests = self.run_exercise(
                "读取不存在的 secret.txt。",
                tool_request("read_file", path="secret.txt"),
                model_reply("文件不存在。"),
            )
            self.assertFalse(Path("secret.txt").exists())

        result = requests[1][-1]
        self.assertEqual(result["call_id"], "call_read_file")
        self.assertIn("FileNotFoundError", result["output"])
        self.assertEqual(reply, "文件不存在。")
