"""先看任一工具的 @tool(...)，再到 _registry.py 看它怎样进入注册表。

导入工具模块 --> @tool(...) 登记 --> get_schemas() 提供工具说明
                               |
                               +--> execute() 按工具名调用函数
"""

# 导入模块时，Python 会执行其中的 @tool(...)。
from . import edit_file as edit_file
from . import fetch_url as fetch_url
from . import get_time as get_time
from . import list_dir as list_dir
from . import read_file as read_file
from . import run_shell as run_shell
from . import write_file as write_file
from ._registry import execute as execute
from ._registry import get_schemas as get_schemas
