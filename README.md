# AI-agent

## 第二章 · 工具注册

这是一个 Python 命令行 Agent。它通过 Responses API 请求模型，执行模型选择的本地工具，再把工具结果交给模型决定下一步。使用 DeepSeek 的 `deepseek-flash`。

### 运行

需要 Python 3.14、`uv` 和已配置的 `DEEPSEEK_API_KEY`。

```sh
uv sync --locked
uv run --locked agent/agent.py

# 也可以只执行一个任务。
uv run --locked agent/agent.py '读取 agent/agent.py，用中文三句话总结。'
```

对话模式会保留当前会话的消息，输入 `exit` 或 `quit` 退出。

也可以把 `.env.example` 复制为 `.env` 并填入密钥，再用 `uv run --locked --env-file .env agent/agent.py "你的任务"`。

### 阅读顺序

`agent/instructions.md` 是随每轮请求发送的系统指令，`agent/agent.py` 负责运行和工具执行。

先读 `agent/agent.py` 的 `run()`，看它怎样请求模型、执行工具并回传结果。再打开 `agent/tools/` 下任一工具文件，跟一次 `@tool(...)` 注册。模型通过 `get_schemas()` 得到工具说明，运行循环通过 `execute()` 按名称运行工具。新增工具时，在 `agent/tools/` 里放一个带 `@tool(...)` 的 Python 文件。包入口会自动导入同一层的公开模块，下划线开头的文件留给内部实现。

当前工具可以列目录和读写文件。执行 Shell 命令和获取网页都需要人工确认。网页工具只请求用户确认过的 HTTP 或 HTTPS 地址，遇到重定向会返回错误。执行器会把参数和运行错误回传给模型，并限制工具结果的长度。工具以当前进程权限运行，回传给模型的内容会发往所选提供商。练习时请使用临时目录和测试文件。

### 检查

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ty check
```
