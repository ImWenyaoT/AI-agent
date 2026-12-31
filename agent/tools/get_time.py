from datetime import datetime

from ._registry import _params, tool


@tool("get_time", "返回本机当前时间，包含时区偏移。", _params())
def get_time() -> str:
    local_time = datetime.now().astimezone()
    return local_time.isoformat(timespec="seconds")
