"""第五章练习：目录常驻，正文按需加载，文件工具不能改写技能。"""

import runpy
import sys
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from _agent_exercise import (
    AGENT_PATH,
    AgentExerciseCase,
    model_reply,
    patch_workspace,
    tool_request,
)


class Lesson05Exercises(AgentExerciseCase):
    def setUp(self):
        self.enterContext(
            patch.object(sys, "path", [str(AGENT_PATH.parent), *sys.path])
        )
        self.skills = import_module("lib.skills")
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch_workspace(self.root))
        self.enterContext(patch.object(self.skills, "SKILLS_DIR", self.root / "skills"))
        self.path = self.root / "skills" / "report" / "SKILL.md"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            "---\ndescription: 周报: 汇总进度\n---\n先列本周成果", encoding="utf-8"
        )

    def test_unclosed_header_is_body_text(self):
        text = "---\nname: report\n正文"
        self.assertEqual(self.skills.parse_skill(text), ({}, text))

    def test_catalog_excludes_body(self):
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test"}):
            agent = runpy.run_path(str(AGENT_PATH))
        (self.root / "AGENTS.md").write_text("请用中文", encoding="utf-8")
        instructions = agent["build_instructions"]()
        self.assertIn("请用中文", instructions)
        self.assertIn("report：周报: 汇总进度", instructions)
        self.assertNotIn("先列本周成果", instructions)

    def test_load_skill_by_name(self):
        _, requests = self.run_exercise(
            "写周报", tool_request("load_skill", name="report"), model_reply("完成")
        )
        self.assertEqual(requests[1][-1]["output"], "[skill] report\n先列本周成果")

    def test_unknown_skill_lists_available_names(self):
        _, requests = self.run_exercise(
            "查找技能",
            tool_request("load_skill", name="../missing"),
            model_reply("未找到"),
        )
        self.assertIn("可用技能：report", requests[1][-1]["output"])

    def test_skill_directory_is_read_only(self):
        approval = import_module("lib.approval")
        manager = approval.PermissionManager()
        for name in ("write_file", "edit_file"):
            decision = manager.check(
                name, {"path": str(self.path)}, approval.Approval.NEVER
            )
            self.assertFalse(decision.allowed)
            self.assertIn("只读", decision.reason)

    def test_cleanup_keeps_skill_and_three_recent_outputs(self):
        compact = import_module("lib.compact")
        items = [
            {"type": "function_call_output", "output": text}
            for text in ["old", "[skill] report", "a", "b", "c"]
        ]
        items.append({"role": "user", "content": "继续"})
        compact.clear_old_tool_outputs(items)
        self.assertEqual(items[0]["output"], compact.PLACEHOLDER)
        self.assertEqual(items[1]["output"], "[skill] report")
        self.assertEqual(items[2]["output"], "a")
