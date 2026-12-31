"""第三章练习：在实际执行之前裁决权限，拒绝也要回传。

前半部分走真实 Agent 循环。后半部分对应教程里的权限检查测试：
只读不询问、越界即使愿意放行也拒绝、危险命令直接拦截、未知工具要确认、
write_file 可以记住批准，run_shell 每次都问。
"""

import subprocess
import sys
import unittest
from contextlib import chdir, redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from _agent_exercise import (
    AGENT_PATH,
    AgentExerciseCase,
    model_reply,
    patch_workspace,
    tool_request,
)


def load_approval():
    module_path = [str(AGENT_PATH.parent), *sys.path]
    with patch.object(sys, "path", module_path):
        approval = import_module("lib.approval")
        workspace = import_module("lib.workspace")
    return approval, workspace


def make_permissions(answer: str):
    approval, _ = load_approval()
    calls = []

    def ask(name, args, can_remember_approval=False):
        calls.append(name)
        return answer, ""

    return approval.PermissionManager(ask=ask), calls, approval.Approval


class Lesson03Exercises(AgentExerciseCase):
    def test_returns_user_reason_without_writing(self):
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", side_effect=["n", "先看内容"]),
        ):
            _, requests = self.run_exercise(
                "写文件",
                tool_request("write_file", path="notes.txt", content="草稿"),
                model_reply("收到拒绝原因"),
            )
            self.assertFalse(Path("notes.txt").exists())

        result = requests[1][-1]
        self.assertEqual(result["call_id"], "call_write_file")
        self.assertIn("[权限拒绝]", result["output"])
        self.assertIn("先看内容", result["output"])

    def test_remembered_write_permission_still_checks_workspace(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "workspace"
            workspace.mkdir()
            with chdir(workspace), patch("builtins.input", return_value="a") as confirm:
                _, requests = self.run_exercise(
                    "写三个文件",
                    tool_request("write_file", path="first.txt", content="一"),
                    tool_request("write_file", path="second.txt", content="二"),
                    tool_request("write_file", path="../outside.txt", content="三"),
                    model_reply("第三个文件越界"),
                )

            confirm.assert_called_once()
            self.assertTrue((workspace / "first.txt").exists())
            self.assertTrue((workspace / "second.txt").exists())
            self.assertFalse((root / "outside.txt").exists())

        self.assertIn("[权限拒绝]", requests[3][-1]["output"])

    def test_edit_outside_workspace_is_rejected_without_prompt(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "workspace"
            workspace.mkdir()
            outside = root / "outside.txt"
            outside.write_text("原文", encoding="utf-8")
            with chdir(workspace), patch("builtins.input") as confirm:
                _, requests = self.run_exercise(
                    "编辑文件",
                    tool_request(
                        "edit_file", path=str(outside), old="原文", new="新文"
                    ),
                    model_reply("编辑拒绝"),
                )
            confirm.assert_not_called()
            self.assertEqual(outside.read_text(encoding="utf-8"), "原文")

        self.assertIn("[权限拒绝]", requests[1][-1]["output"])

    def test_noninteractive_write_is_rejected(self):
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input") as confirm,
        ):
            _, requests = self.run_exercise(
                "写文件",
                tool_request("write_file", path="notes.txt", content="草稿"),
                model_reply("无法确认"),
                interactive=False,
            )
            self.assertFalse(Path("notes.txt").exists())
        confirm.assert_not_called()
        self.assertIn("非交互环境", requests[1][-1]["output"])

    def test_invalid_arguments_still_return_tool_result(self):
        cases = (
            ("{", "参数不是合法的 JSON"),
            ("[]", "参数必须是 JSON 对象"),
            ('{"path": 123}', "参数值必须是字符串"),
        )
        for arguments, expected in cases:
            with self.subTest(arguments=arguments):
                response = tool_request("write_file", path="notes.txt")
                response.output[0].arguments = arguments
                with patch("builtins.input") as confirm:
                    _, requests = self.run_exercise(
                        "写文件",
                        response,
                        model_reply("参数有误"),
                    )
                confirm.assert_not_called()
                result = requests[1][-1]
                self.assertEqual(result["call_id"], "call_write_file")
                self.assertIn(expected, result["output"])

    def test_file_tools_use_workspace_paths_even_when_called_directly(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            workspace = root / "workspace"
            workspace.mkdir()
            outside = root / "outside.txt"
            outside.write_text("保留原样", encoding="utf-8")
            (workspace / "shortcut.txt").symlink_to(outside)
            module_path = [str(AGENT_PATH.parent), *sys.path]

            with chdir(root), patch.object(sys, "path", module_path):
                tools = import_module("tools")
                with patch_workspace(workspace):
                    self.assertIn(
                        "已写入",
                        tools.execute(
                            "write_file", {"path": "notes.txt", "content": "工作区内容"}
                        ),
                    )
                    self.assertEqual(
                        tools.execute("read_file", {"path": "notes.txt"}),
                        "工作区内容",
                    )
                    self.assertIn("notes.txt", tools.execute("list_dir", {"path": "."}))
                    self.assertIn(
                        "[权限拒绝]",
                        tools.execute("read_file", {"path": "shortcut.txt"}),
                    )
                    self.assertIn(
                        "[权限拒绝]",
                        tools.execute(
                            "write_file", {"path": "../outside.txt", "content": "覆盖"}
                        ),
                    )
            self.assertEqual(outside.read_text(encoding="utf-8"), "保留原样")
            self.assertFalse((root / "notes.txt").exists())

    def test_shell_timeout_returns_result_and_starts_in_workspace(self):
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            patch("builtins.input", return_value="y"),
            patch(
                "subprocess.run", side_effect=subprocess.TimeoutExpired("pwd", 60)
            ) as shell,
        ):
            _, requests = self.run_exercise(
                "查看命令的工作目录",
                tool_request("run_shell", command="pwd"),
                model_reply("命令超时"),
            )
            self.assertEqual(shell.call_args.kwargs["cwd"], Path.cwd())
            self.assertEqual(shell.call_args.kwargs["timeout"], 60)

        result = requests[1][-1]
        self.assertEqual(result["call_id"], "call_run_shell")
        self.assertIn("[超时]", result["output"])


class Lesson03PermissionChecks(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.workspace = Path(self.folder.name).resolve()
        module_path = [str(AGENT_PATH.parent), *sys.path]
        self.path_patch = patch.object(sys, "path", module_path)
        self.path_patch.__enter__()
        import_module("tools")
        self.workspace_patch = patch_workspace(self.workspace)
        self.workspace_patch.__enter__()

    def tearDown(self):
        self.workspace_patch.__exit__(None, None, None)
        self.path_patch.__exit__(None, None, None)
        self.folder.cleanup()

    def test_approval_prompt_escapes_control_characters(self):
        approval, _ = load_approval()
        cases = (
            ("run_shell", {"command": "echo A\rB\x1b"}),
            ("write_file", {"path": "a\rb.txt", "content": "第一行\n第二行\x1b"}),
        )
        for name, arguments in cases:
            with self.subTest(tool=name):
                output = StringIO()
                with (
                    patch("sys.stdin.isatty", return_value=True),
                    patch("builtins.input", side_effect=["n", ""]),
                    redirect_stdout(output),
                ):
                    decision = approval.PermissionManager().check(
                        name, arguments, approval.Approval.ALWAYS
                    )
                self.assertFalse(decision.allowed)
                displayed = output.getvalue()
                self.assertNotIn(chr(13), displayed)
                self.assertNotIn(chr(27), displayed)
                for value in arguments.values():
                    self.assertIn(repr(value), displayed)

    def test_read_needs_no_confirm(self):
        pm, calls, Approval = make_permissions("n")
        self.assertTrue(
            pm.check("read_file", {"path": "README.md"}, Approval.NEVER).allowed
        )
        self.assertEqual(calls, [])

    def test_path_escape_denied_even_if_user_would_allow(self):
        pm, calls, Approval = make_permissions("y")
        self.assertFalse(
            pm.check("read_file", {"path": "../../etc/passwd"}, Approval.NEVER).allowed
        )
        self.assertFalse(
            pm.check(
                "write_file",
                {"path": "/etc/hosts", "content": "x"},
                Approval.SESSION,
            ).allowed
        )
        self.assertEqual(calls, [])

    def test_dangerous_shell_denied(self):
        pm, calls, Approval = make_permissions("y")
        self.assertFalse(
            pm.check("run_shell", {"command": "sudo rm -rf /"}, Approval.ALWAYS).allowed
        )
        self.assertEqual(calls, [])

    def test_shell_needs_confirm(self):
        pm, calls, Approval = make_permissions("y")
        self.assertTrue(
            pm.check("run_shell", {"command": "ls"}, Approval.ALWAYS).allowed
        )
        self.assertEqual(calls, ["run_shell"])

    def test_unknown_tool_defaults_to_confirm(self):
        pm, calls, Approval = make_permissions("n")
        registry = import_module("lib.registry")
        self.assertEqual(registry.get_approval("send_email"), Approval.ALWAYS)
        self.assertFalse(
            pm.check("send_email", {}, registry.get_approval("send_email")).allowed
        )
        self.assertEqual(calls, ["send_email"])

    def test_always_only_applies_to_write_file(self):
        pm, calls, Approval = make_permissions("a")
        pm.check("write_file", {"path": "a.txt", "content": ""}, Approval.SESSION)
        pm.check("write_file", {"path": "b.txt", "content": ""}, Approval.SESSION)
        self.assertEqual(calls, ["write_file"])
        pm.check("run_shell", {"command": "ls"}, Approval.ALWAYS)
        pm.check("run_shell", {"command": "ls"}, Approval.ALWAYS)
        self.assertEqual(calls.count("run_shell"), 2)
