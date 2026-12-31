"""加载本目录的工具。先看文件怎样被导入，再到 _registry.py 看 @tool(...)。

查找工具文件 --> 导入模块 --> @tool(...) 登记 --> get_schemas() 提供工具说明
                                      |
                                      +--> execute() 按工具名调用函数
"""

from importlib import import_module
from pathlib import Path

from ._registry import execute as execute
from ._registry import get_schemas as get_schemas

tools_directory = Path(__file__).parent
tool_files = sorted(tools_directory.glob("*.py"))
for tool_file in tool_files:
    # 下划线开头的文件留给包入口和注册表。
    if tool_file.name.startswith("_"):
        continue
    # 导入会执行文件里的 @tool(...)，把函数登记到同一份表里。
    import_module(f".{tool_file.stem}", package=__name__)
