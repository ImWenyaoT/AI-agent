# AI-agent

## 第一章 · 最小工具调用 Agent

这是一个 Python 命令行 Agent。它通过 Responses API 请求模型，执行模型选择的本地工具，再把工具结果交给模型决定下一步。默认使用 DeepSeek 的 `deepseek-flash`。

### 运行

需要 Python 3.14、`uv` 和已配置的 `DEEPSEEK_API_KEY`。

```sh
uv sync --locked
uv run --locked agent/agent.py '读取 agent/agent.py，用中文三句话总结。'
```

也可以把 `.env.example` 复制为 `.env` 并填入密钥，再用 `uv run --locked --env-file .env agent/agent.py "你的任务"`。如需使用 OpenAI，设置 `AGENT_PROVIDER=openai` 和 `OPENAI_API_KEY`。

### 阅读顺序

`agent/instructions.md` 是随每轮请求发送的系统指令，`agent/agent.py` 负责运行和工具执行。

从 `agent/agent.py` 的 `main()` 进入 `run()`。先跟踪 `input_items` 怎样从用户任务变成包含工具请求和工具结果的记录，再看 `TOOLS` 和 `TOOL_FUNCTIONS` 怎样通过工具名接起来。

当前工具支持读文件、覆盖写入文件、执行需人工确认的 Shell 命令。工具以当前进程权限运行，回传给模型的内容会发往所选提供商。练习时请使用临时目录和测试文件。

第二章将在 `agent/` 下拆出 `tools.py`，深入工具注册。

### 检查

```sh
uv run --locked ruff check agent/agent.py
uv run --locked ruff format --check agent/agent.py
uv run --locked ty check agent/agent.py
```
