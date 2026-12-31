from lib import workspace
from lib.approval import Approval
from lib.registry import string_parameters, tool


@tool(
    "edit_file",
    "仅当原文在文件中恰好出现一次时替换它。",
    string_parameters(path="文件路径", old="要替换的原文", new="替换后的文字"),
    approval=Approval.ALWAYS,
)
def edit_file(path: str, old: str, new: str) -> str:
    if not old:
        return "编辑失败：请提供非空的原文。"

    file_path = workspace.resolve_in_workspace(path)
    if file_path is None:
        return "[权限拒绝] 路径在工作区之外。"
    text = file_path.read_text(encoding="utf-8", newline="")
    # read_file 会把 CRLF 转成 LF。编辑 CRLF 文件时，把参数转回文件的换行格式。
    if "\r\n" in text and "\n" not in text.replace("\r\n", ""):
        old = old.replace("\r\n", "\n")
        old = old.replace("\n", "\r\n")
        new = new.replace("\r\n", "\n")
        new = new.replace("\n", "\r\n")

    # LeetCode 28 对应第一次 find()，找到原文第一次出现的位置。
    # https://leetcode.cn/problems/find-the-index-of-the-first-occurrence-in-a-string/
    # 想复习手写匹配，可以看灵茶山艾府字符串题单的 KMP 模板。
    # https://leetcode.cn/discuss/post/SJFwQI/
    first_match = text.find(old)
    if first_match == -1:
        return "编辑失败：找不到原文。请重新读取文件，提供包含更多上下文的准确原文。"

    # 向后移一个字符再找，也能发现重叠的匹配，例如 aa 在 aaa 中出现两次。
    second_match = text.find(old, first_match + 1)
    if second_match != -1:
        return "编辑失败：原文出现多次。请提供包含更多上下文的原文。"

    updated_text = text.replace(old, new, 1)
    file_path.write_text(updated_text, encoding="utf-8", newline="")
    relative_path = file_path.relative_to(workspace.WORKSPACE)
    return f"已编辑 {relative_path}，替换了一处原文。"
