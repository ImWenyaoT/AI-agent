"""第二章练习：新增工具可以沿同一条路径执行，错误回传后也可以换一个工具。"""

import shlex
import sys
from contextlib import chdir
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from _agent_exercise import AgentExerciseCase, model_reply, tool_request


class Lesson02Exercises(AgentExerciseCase):
    def test_prints_first_ten_fibonacci_numbers(self):
        source = (
            "a, b = 0, 1\n"
            "for _ in range(10):\n"
            "    print(a, end=' ')\n"
            "    a, b = b, a + b\n"
        )
        command = f"{shlex.quote(sys.executable)} fib.py"
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", return_value="y"),
        ):
            _, requests = self.run_exercise(
                "写 fib.py 并验证斐波那契数列的前 10 项。",
                tool_request("write_file", path="fib.py", content=source),
                tool_request("run_shell", command=command),
                model_reply("已验证前 10 项。"),
            )

        status, output = requests[2][-1]["output"].split("\n", 1)
        self.assertEqual(status, "[退出码 0]")
        self.assertEqual(output.strip(), "0 1 1 2 3 5 8 13 21 34")

    def test_registered_time_tool_returns_local_time(self):
        _, requests = self.run_exercise(
            "现在几点？",
            tool_request("get_time"),
            model_reply("已读取本机时间。"),
        )

        result = requests[1][-1]
        self.assertEqual(result["call_id"], "call_get_time")
        local_time = datetime.fromisoformat(result["output"])
        self.assertIsNotNone(local_time.utcoffset())

    def test_edit_tool_replaces_only_unique_text(self):
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", return_value="y"),
        ):
            notes = Path("notes.txt")
            notes.write_text("重复 重复 独有", encoding="utf-8")

            _, requests = self.run_exercise(
                "替换文件里的重复文字。",
                tool_request("edit_file", path="notes.txt", old="重复", new="更新"),
                model_reply("原文出现多次。"),
            )
            self.assertIn("出现多次", requests[1][-1]["output"])
            self.assertEqual(notes.read_text(encoding="utf-8"), "重复 重复 独有")

            self.run_exercise(
                "替换文件里的独有文字。",
                tool_request("edit_file", path="notes.txt", old="独有", new="更新"),
                model_reply("已更新。"),
            )
            self.assertEqual(notes.read_text(encoding="utf-8"), "重复 重复 更新")

    def test_edits_multiline_text_returned_from_a_crlf_file(self):
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", return_value="y"),
        ):
            notes = Path("notes.txt")
            notes.write_bytes(b"one\r\ntwo\r\n")

            _, requests = self.run_exercise(
                "读取 notes.txt，再替换其中的两行。",
                tool_request("read_file", path="notes.txt"),
                tool_request(
                    "edit_file",
                    path="notes.txt",
                    old="one\ntwo",
                    new="first\nsecond",
                ),
                model_reply("已编辑。"),
            )

            self.assertEqual(requests[1][-1]["output"], "one\ntwo\n")
            self.assertEqual(notes.read_bytes(), b"first\r\nsecond\r\n")

    def test_returns_missing_file_error_then_lists_directory(self):
        with TemporaryDirectory() as folder, chdir(folder):
            reply, requests = self.run_exercise(
                "读取不存在的 notes.txt。",
                tool_request("read_file", path="notes.txt"),
                tool_request("list_dir", path="."),
                model_reply("文件不存在。"),
            )
            self.assertFalse(Path("notes.txt").exists())

        error = requests[1][-1]
        self.assertEqual(error["call_id"], "call_read_file")
        self.assertIn("FileNotFoundError", error["output"])
        self.assertEqual(requests[2][-1]["call_id"], "call_list_dir")
        self.assertEqual(requests[2][-1]["output"], "(空目录)")
        self.assertEqual(reply, "文件不存在。")
