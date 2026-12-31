import subprocess

from ._registry import string_parameters, tool


@tool(
    "run_shell",
    "经用户确认后执行 Shell 命令，返回退出码和输出。",
    string_parameters(command="要执行的命令"),
)
def run_shell(command: str) -> str:
    answer = input(f"\n[需要确认] 执行命令：{command}\n允许？(y/n) ")
    confirmation = answer.strip().lower()
    if confirmation != "y":
        return "用户拒绝执行该命令"

    completed = subprocess.run(
        command,
        check=False,
        shell=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = completed.stdout + completed.stderr
    display_output = output or "(无输出)"
    return f"[退出码 {completed.returncode}]\n{display_output}"
