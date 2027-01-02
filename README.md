# AI-agent

一个用 Python 从零实现的命令行 Agent。用 OpenAI Python SDK 请求 DeepSeek 的 Responses 接口，自己实现工具调用、审批和会话管理。

## 运行

需要 Python 3.14 和 `uv`。复制 [.env.example](.env.example) 为 `.env`，填入 `DEEPSEEK_API_KEY`，然后运行：

```sh
uv sync --locked
uv run --locked --env-file .env agent/agent.py
```

默认以当前目录为工作区。可以用 `NAMI_WORKSPACE` 指定专门的练习目录。

## 章节索引

| 章节 | 代码入口 | 练习测试 |
| --- | --- | --- |
| 01 · 最小 Agent | [Agent 主循环](agent/agent.py) | [Lesson 01](tests/test_lesson_01.py) |
| 02 · 工具注册 | [工具目录](agent/tools/) · [注册表](agent/lib/registry.py) | [Lesson 02](tests/test_lesson_02.py) |
| 03 · 工具权限 | [审批](agent/lib/approval.py) · [工作区](agent/lib/workspace.py) | [Lesson 03](tests/test_lesson_03.py) |
| 04 · 上下文管理 | [截断、清理与摘要](agent/lib/compact.py) · [会话保存](agent/lib/session.py) | [Lesson 04](tests/test_lesson_04.py) |
| 05 · 按需加载技能 | [技能目录](agent/skills/) · [发现技能](agent/lib/skills.py) · [加载正文](agent/tools/load_skill.py) | [Lesson 05](tests/test_lesson_05.py) |

## 测试与检查

章节测试使用预设的模型回复，可离线运行。加上 `-p 'test_lesson_04.py'` 可只跑第四章。

```sh
uv run --locked python -m unittest discover -s tests
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ty check
```
