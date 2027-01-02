"""启动时把技能名称和用途列给模型，调用 load_skill 时再提供正文。"""

from dataclasses import dataclass
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
SKILLS_DIR = AGENT_DIR / "skills"
SKILL_MARK = "[skill]"


@dataclass
class SkillMetadata:
    description: str
    path: Path


def parse_skill(text: str) -> tuple[dict[str, str], str]:
    """只解析开头两个 --- 之间的单行 key: value。"""

    # LeetCode Hot 100 第 20 题「有效的括号」也涉及分隔符配对。
    # https://leetcode.cn/problems/valid-parentheses/
    # 这里的分隔符只有一层，从首行的 --- 向后扫描到下一个 --- 即可。
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text.strip()

    metadata = {}
    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            return metadata, "\n".join(lines[index + 1 :]).strip()
        # 只切第一个冒号，保留 description 里可能出现的其他冒号。
        key, separator, value = line.partition(":")
        if separator:
            metadata[key.strip()] = value.strip()
    return {}, text.strip()


def discover_skills() -> dict[str, SkillMetadata]:
    skills = {}
    for path in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            continue
        metadata, _ = parse_skill(path.read_text(encoding="utf-8"))
        description = metadata.get("description")
        if not description:
            print(f"跳过 {path}，缺少 description")
            continue
        name = metadata.get("name") or path.parent.name
        skills[name] = SkillMetadata(description, path)
    return skills


def render_available_skills() -> str:
    skills = discover_skills()
    if not skills:
        return ""

    prompt = AGENT_DIR / "instructions" / "skills.md"
    lines = [prompt.read_text(encoding="utf-8").strip()]
    for name, skill in skills.items():
        lines.append(f"- {name}：{skill.description}")
    return "\n".join(lines)
