"""发现并加载当前目录的工具。

启动时
  -> 查找公开的 Python 模块
  -> 导入模块，触发其中的 @tool(...)
  -> 把工具说明、审批方式和函数存入注册表

运行时
  |-- get_schemas() 向模型提供工具说明
  |-- get_approval() 读取工具的审批声明
  `-- execute() 按名字调用函数

想看登记和查找怎么工作，读 lib/registry.py。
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
