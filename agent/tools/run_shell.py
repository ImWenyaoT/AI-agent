import subprocess

from lib import workspace
from lib.approval import Approval
from lib.registry import string_parameters, tool


@tool(
    "run_shell",
    "经用户确认后执行 Shell 命令，返回退出码和输出。",
    string_parameters(command="要执行的命令"),
    approval=Approval.ALWAYS,
)
def run_shell(command: str) -> str:
    # cwd 设置命令的起始目录。逐条确认由调用入口根据 Approval.ALWAYS 处理。
    try:
        completed = subprocess.run(
            command,
            check=False,
            shell=True,
            cwd=workspace.WORKSPACE,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return "[超时] 命令在 60 秒内未完成。请缩小命令的处理范围。"
    output = completed.stdout + completed.stderr
    return f"[退出码 {completed.returncode}]\n{output or '(无输出)'}"
