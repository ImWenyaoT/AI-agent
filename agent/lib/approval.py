"""在工具执行前检查权限。先读 check()，再看 _ask_terminal()。

check()
  |-- 违反全局规则：直接拒绝
  |-- 无需确认或本次会话已批准：放行
  `-- 其余调用：询问用户，收集决定和可选的拒绝原因
"""

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from lib import skills, workspace


class Approval(Enum):
    NEVER = "never"  # 通过全局规则后，无需人工确认。
    ALWAYS = "always"  # 每次都问
    SESSION = "session"  # 可以允许一次，也可以允许到会话结束


# 会带 path 参数的文件工具。硬规则要先把路径解析到工作区内。
FILE_TOOLS = {"read_file", "write_file", "list_dir", "edit_file"}

# 明显危险的命令。这是安全带，挡住手滑生成的写法，防不住有意绕过的命令。
SHELL_DENY_PATTERNS = [
    r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(/|~|\*)",
    r"\bsudo\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r":\(\)\s*\{",
    r"(curl|wget)\b.*\|\s*(sh|bash)\b",
    r">\s*/dev/sd",
]


@dataclass
class Decision:
    allowed: bool
    reason: str = ""


def _format_call(name: str, args: dict[str, str]) -> str:
    """给用户展示将要执行的实际参数。"""
    # 只转义展示文本，防止参数中的控制字符改变审批提示。
    if name == "run_shell":
        return f"  $ {args.get('command', '')!r}"
    if name == "write_file":
        content = args.get("content", "")
        preview = repr(content[:400])
        if len(content) > 400:
            preview += f"\n...（已截断，共 {len(content)} 字符）"
        return f"  路径：{args.get('path')!r}\n    {preview}"
    return f"  {args!r}"


class PermissionManager:
    def __init__(
        self,
        ask: Callable[[str, dict[str, str], bool], tuple[str, str]] | None = None,
    ) -> None:
        self.session_approved_tools: set[str] = set()
        # 测试可以传入假的 ask，不必真的在终端里输入。
        self.ask = ask or self._ask_terminal

    def check(self, name: str, args: dict[str, str], approval: Approval) -> Decision:
        # 硬规则先于人工确认，用户不能批准越界的文件操作。
        if name in FILE_TOOLS:
            path = args.get("path", ".")
            target = workspace.resolve_in_workspace(path)
            if target is not None and name in {"write_file", "edit_file"}:
                if target.is_relative_to(skills.SKILLS_DIR.resolve()):
                    return Decision(False, "技能目录只读。")
            if target is None:
                return Decision(
                    False,
                    f"路径 {path!r} 在工作区 {workspace.WORKSPACE} 之外，禁止访问。",
                )

        if name == "run_shell":
            command = args.get("command", "")
            for pattern in SHELL_DENY_PATTERNS:
                if re.search(pattern, command):
                    return Decision(
                        False, f"命令命中危险模式，已被策略拦截：{command!r}"
                    )

        # 会话批准只跳过人工确认。工作区和命令规则每次都要检查。
        if approval is Approval.NEVER:
            return Decision(True)
        if approval is Approval.SESSION and name in self.session_approved_tools:
            return Decision(True)

        return self._confirm(name, args, approval is Approval.SESSION)

    def _confirm(self, name: str, args: dict[str, str], can_remember: bool) -> Decision:
        answer, note = self.ask(name, args, can_remember)
        if answer == "a" and can_remember:
            self.session_approved_tools.add(name)
            return Decision(True)
        if answer == "y":
            return Decision(True)

        reason = "用户拒绝了这次操作。"
        if note:
            reason += f"原因：{note}。"
        reason += "不要重试同一操作；请换一种方式，或向用户说明你想做什么、为什么。"
        return Decision(False, reason)

    def _ask_terminal(
        self, name: str, args: dict[str, str], can_remember: bool
    ) -> tuple[str, str]:
        if not sys.stdin.isatty():
            # 管道或脚本里没有人可以确认，当作拒绝。
            return "n", "当前是非交互环境，无法确认"

        print(f"\n⚠️  Agent 想执行：{name!r}")
        print(_format_call(name, args))
        options = "[y]允许 / [n]拒绝"
        if can_remember:
            options += " / [a]本次会话一直允许"
        while True:
            answer = input(f"{options} > ").strip().lower()
            if answer in ("y", "n") or (answer == "a" and can_remember):
                break
        note = ""
        if answer == "n":
            note = input("拒绝原因（可选，回车跳过）> ").strip()
        return answer, note
