"""加载本目录的工具。先看文件怎样被导入，再到 lib/registry.py 看 @tool(...)。

查找工具文件 --> 导入模块 --> @tool(...) 登记 --> get_schemas() 提供工具说明
                                      |
                                      +--> get_approval() 读取审批声明
                                      |
                                      +--> execute() 按工具名调用函数

本目录只放工具。登记、审批和工作区解析在 lib/。
每个工具在自己的 @tool(...) 里写 approval。
"""

from importlib import import_module
from pathlib import Path

from lib.registry import execute as execute
from lib.registry import get_approval as get_approval
from lib.registry import get_schemas as get_schemas

tools_directory = Path(__file__).parent
tool_files = sorted(tools_directory.glob("*.py"))
for tool_file in tool_files:
    # __init__.py 以下划线开头，不会被当成工具。
    if tool_file.name.startswith("_"):
        continue
    import_module(f".{tool_file.stem}", package=__name__)
