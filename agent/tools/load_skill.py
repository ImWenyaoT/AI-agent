"""按目录中登记的技能名读取正文，附件只列文件名。"""

from lib import skills, workspace
from lib.approval import Approval
from lib.registry import string_parameters, tool


@tool(
    "load_skill",
    "读取可用技能列表中指定技能的完整说明。",
    string_parameters(name="技能名"),
    approval=Approval.NEVER,
)
def load_skill(name: str) -> str:
    available = skills.discover_skills()
    if name not in available:
        return f"没有名为 {name!r} 的技能，可用技能：{', '.join(available) or '无'}"

    path = available[name].path
    _, body = skills.parse_skill(path.read_text(encoding="utf-8"))
    output = f"{skills.SKILL_MARK} {name}\n{body}"

    if path.parent.is_relative_to(workspace.WORKSPACE):
        extras = sorted(p.name for p in path.parent.iterdir() if p != path)
        if extras:
            directory = path.parent.relative_to(workspace.WORKSPACE)
            output += f"\n\n{directory}/ 下还有：{', '.join(extras)}"
    return output
