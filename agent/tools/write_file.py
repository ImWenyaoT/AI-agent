from lib import workspace
from lib.approval import Approval
from lib.registry import string_parameters, tool


@tool(
    "write_file",
    "写入文件，覆盖已有内容，必要时创建父目录。",
    string_parameters(path="文件路径", content="完整文件内容"),
    approval=Approval.SESSION,
)
def write_file(path: str, content: str) -> str:
    # 直接调用文件工具时，也只写入解析后仍在工作区内的路径。
    file_path = workspace.resolve_in_workspace(path)
    if file_path is None:
        return "[权限拒绝] 路径在工作区之外。"
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    relative_path = file_path.relative_to(workspace.WORKSPACE)
    return f"已写入 {relative_path}（{len(content)} 字符）"
