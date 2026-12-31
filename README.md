# AI-agent

## 第三章 · 工具权限

这是一个 Python 命令行 Agent。它通过 Responses API 请求模型，执行模型选择的本地工具，再把工具结果交给模型决定下一步。使用 DeepSeek 的 `deepseek-flash`。

这一章在“模型提出调用”和“工具真正执行”之间加了一道由代码控制的闸门。系统指令不能代替这道闸门：模型只能提出调用，能不能执行由 `handle_tool_call()` 决定。

```text
agent/agent.py          运行循环。handle_tool_call() 先检查权限再执行
agent/tools/            每个工具一个文件，并在 @tool(...) 里声明 approval
agent/lib/registry.py   登记工具、读取审批声明、按名称执行
agent/lib/approval.py   三道关：硬规则、风险分级、人工确认
agent/lib/workspace.py  把路径解析到工作区内
```

对照教程时：`permissions.py` 拆成了 `lib/approval.py` 和 `lib/workspace.py`；工具风险不再集中写在一张表里，而是写在每个工具文件的 `approval=` 上。

### 运行

需要 Python 3.14、`uv` 和已配置的 `DEEPSEEK_API_KEY`。

请在专门的工作区目录里运行，不要把工作区指向主目录。默认工作区是启动时所在的目录，也可以设置 `NAMI_WORKSPACE`。

```sh
uv sync --locked
uv run --locked agent/agent.py

# 也可以只执行一个任务。
uv run --locked agent/agent.py '读取 agent/agent.py，用中文三句话总结。'

# 指定工作区。
export NAMI_WORKSPACE="$PWD"
uv run --locked agent/agent.py '列出当前目录'
```

对话模式会保留当前会话的消息，输入 `exit` 或 `quit` 退出。

也可以把 `.env.example` 复制为 `.env` 并填入密钥，再用 `uv run --locked --env-file .env agent/agent.py "你的任务"`。

### 阅读顺序

`agent/instructions.md` 是随每轮请求发送的系统指令，`agent/agent.py` 负责运行和工具执行。

1. 先读 `agent/agent.py` 的 `run()`，再进入 `handle_tool_call()`。它会解析参数、读取该工具的 `approval`，然后调用 `PermissionManager.check()`。拒绝原因和执行结果都用原来的 `call_id` 回传。
2. 打开 `agent/tools/` 下任一工具文件，跟一次 `@tool(...)`。`read_file`、`list_dir`、`get_time` 是只读，声明 `Approval.NEVER`。`write_file` 声明 `Approval.SESSION`，确认时可以选本次会话一直允许。`edit_file`、`run_shell`、`fetch_url` 声明 `Approval.ALWAYS`，每次都要过目。没写 `approval` 的新工具默认每次确认。
3. 再读 `agent/lib/approval.py`。第 1 关检查工作区路径和明显危险的 Shell 命令，人也不能放行。第 2 关放行只读工具，或本会话已经批准过的工具。第 3 关在终端展示真实参数，等你按 y / n。
4. `agent/lib/workspace.py` 的 `resolve_in_workspace()` 先 `resolve()` 再判断是否仍在工作区内。文件工具检查路径和打开路径用的是同一个函数。
5. `agent/tools/run_shell.py` 从工作区启动命令，超过 60 秒会回传超时提示。这只是起始目录，命令里仍然可以 `cd` 到别处，所以每条命令都要确认。危险命令黑名单只能挡住直白写法。

新增工具时，在 `agent/tools/` 里放一个带 `@tool(...)` 的 Python 文件。包入口会自动导入同一层的工具模块。登记、审批和工作区解析放在 `agent/lib/`，不会被当成工具加载。

当前工具可以列目录、读写文件、执行需人工确认的 Shell 命令，以及读取 HTTP 或 HTTPS 文本。执行器会把参数和运行错误回传给模型，并限制工具结果的长度。工具以当前进程权限运行，回传给模型的内容会发往所选提供商。练习时请使用临时目录和测试文件。

### 动手练习

- 第一章 `tests/test_lesson_01.py`。读源码、写并运行 `fib.py`，以及回传缺失文件错误。
- 第二章 `tests/test_lesson_02.py`。验证斐波那契数列前 10 项、缺失文件后改用目录工具，以及时间和文本编辑两个练习工具。
- 第三章 `tests/test_lesson_03.py`。验证拒绝原因回传、工作区限制、会话授权、非法参数处理，以及权限检查本身：只读不询问、越界和危险命令不问人、未知工具要确认、`write_file` 可记住批准而 `run_shell` 每次都问。

测试使用预设的模型回复驱动真实工具，可以按章节独立运行。摘要质量和模型会不会主动换工具，留给真实对话观察。

```sh
uv run --locked python -m unittest discover -s tests -p 'test_lesson_01.py' -v
uv run --locked python -m unittest discover -s tests -p 'test_lesson_02.py' -v
uv run --locked python -m unittest discover -s tests -p 'test_lesson_03.py' -v
uv run --locked python -m unittest discover -s tests -v
```

### 检查

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ty check
```
