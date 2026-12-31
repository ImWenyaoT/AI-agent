from datetime import datetime

from lib.approval import Approval
from lib.registry import string_parameters, tool


@tool(
    "get_time",
    "返回本机当前时间，包含时区偏移。",
    string_parameters(),
    approval=Approval.NEVER,
)
def get_time() -> str:
    local_time = datetime.now().astimezone()
    return local_time.isoformat(timespec="seconds")
