# 在 Codex 中使用 crewAI

此目录提供 Codex 技能、Windows 安装器和工作流启动器。代码保存在 crewAI fork 内，本机技能通过目录链接使用这里的文件。

Codex 负责理解需求、编辑代码与工作流、启动执行和检查产物。crewAI 负责运行配置好的多智能体任务、角色分工和任务上下文传递。每个智能体可以使用独立的模型、API 地址和密钥。

## 安装到另一台 Windows 电脑

需要 Git、uv 和 Codex。uv 安装说明可在官方文档查看。[uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)

在 PowerShell 中克隆此 fork，然后运行安装器。仓库路径可自行选择。

~~~powershell
git clone https://github.com/DunDunBenDun/crewAI.git C:/crewAI
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/crewAI/integrations/codex/install.ps1
~~~

安装器使用锁文件将 crewAI、CLI、core 和常用工具以 editable 方式安装到仓库 .venv，再把本目录链接到当前 Codex 的 skills/crewai。默认使用 ~/.codex，也支持 CODEX_HOME。重复执行会检查现有安装。-SkipDependencies 适用于依赖环境已就绪的机器。

安装完成后的下一轮对话会加载该技能。在 Codex 输入 $crewai 或用自然语言说明需要 crewAI 协作。

~~~text
使用 $crewai，在 C:/我的游戏/策划 中建立策划和审核两个智能体。
使用我配置的 API。先完善战斗方案，再检查数值与实现风险。
将最终结果保存为这个目录中的 Markdown 文件，并告诉我运行结果。
~~~

新机器的 API 配置由使用者自行填写。

## API、URL 和模型

在仓库根目录创建 .env。该文件已被 Git 忽略。以下内容应替换为供应商提供的值。

~~~dotenv
OPENAI_API_KEY='填写自己的密钥'
OPENAI_BASE_URL='https://provider.example/v1'
OPENAI_MODEL_NAME='填写供应商返回的模型ID'
~~~

`.env` 含有密钥，应限制为当前 Windows 用户可读。创建文件后可以在 PowerShell 中执行以下命令，文件路径请换成实际位置。

~~~powershell
icacls 'C:/crewAI/.env' /inheritance:r /grant:r "${env:USERNAME}:(R,W)" '*S-1-5-18:(R)' '*S-1-5-32-544:(R)'
~~~

启动器按以下优先级加载配置，从上到下逐步覆盖。

1. 仓库根 .env，或 --env-file 指定的默认文件
2. 当前进程的环境变量
3. --project 指定工作目录的 .env

API 地址应填写实际 API 基础地址。模型列表通常由该地址下的 /models 返回。Codex 可使用已配置的连接查询模型，再按你的选择设置不同智能体。

工作流中通过 LLM 对象分别配置模型。兼容 OpenAI 的第三方服务可以使用下面的形式。

~~~python
import os
from crewai import Agent, LLM

llm = LLM(
    model=os.environ["OPENAI_MODEL_NAME"],
    provider="openai",
    custom_openai=True,
    base_url=os.environ["OPENAI_BASE_URL"],
    api_key=os.environ["OPENAI_API_KEY"],
    api="responses",
)
planner = Agent(
    role="游戏策划",
    goal="根据项目资料完善游戏设计",
    backstory="熟悉项目约束与玩法设计的策划。",
    llm=llm,
)
~~~

api 使用供应商实际支持的 responses 或 completions。推理强度可通过 reasoning_effort 配置，接受的值由模型和服务决定。审核、程序等角色可各自创建另一个 LLM，分别指定模型、地址和环境变量中的密钥。JSON Agent 的 llm 字段同样支持对象配置，其中的字符串按字面值读取。

crewAI 的 API 调用使用这些连接，费用计入相应供应商。Codex 对话模型在 Codex 中单独选择。

## 在普通工作目录中执行

让 Codex 根据任务编写 workflow.py，调用 crewAI 的 Agent、Task、Crew 或 Flow，然后使用 SDK 入口运行。它直接使用 fork 的 .venv，工作目录可以是策划文件夹或游戏项目目录。

~~~powershell
& 'C:/crewAI/.venv/Scripts/python.exe' 'C:/crewAI/integrations/codex/scripts/run.py' --project 'C:/我的游戏/策划' --python 'workflow.py'
~~~

--python 的相对路径以工作目录为基准。-- 后可传递脚本自己的参数。运行过程实时输出，返回脚本退出码，生成的相对路径文件写入工作目录。

--project 和 --env-file 的相对路径以调用命令时的目录为基准。上面的示例使用绝对路径。

## 使用现有 CrewAI 项目

省略 --python 时，启动器调用原生 crewai CLI，并转发 -- 后的参数。默认命令为 run。

~~~powershell
& 'C:/crewAI/.venv/Scripts/python.exe' 'C:/crewAI/integrations/codex/scripts/run.py' --project 'C:/我的游戏/工作流' -- run --inputs '{"topic":"战斗设计"}'
& 'C:/crewAI/.venv/Scripts/python.exe' 'C:/crewAI/integrations/codex/scripts/run.py' -- --help
~~~

原生 CLI 支持 Crew、Flow 和单 Agent 项目，使用项目自身的 pyproject.toml、锁文件和工作目录。启动器先用此 fork 的 .venv 加载 CLI，CLI 随后通过 uv run 按项目配置准备或使用项目运行环境。JSON Crew 在 pyproject.toml 的 [tool.crewai] 中配置 type="crew" 和 definition="crew.jsonc"。命令行 run --definition 用于声明式 Flow。

需要现有项目也使用此 fork 时，在项目的 pyproject.toml 中绑定相应子包的 editable 路径。所有路径应换成这台电脑的实际仓库位置，再由项目目录执行 uv sync。

~~~toml
[tool.uv.sources]
crewai = { path = "C:/crewAI/lib/crewai", editable = true }
crewai-core = { path = "C:/crewAI/lib/crewai-core", editable = true }
crewai-cli = { path = "C:/crewAI/lib/cli", editable = true }
crewai-tools = { path = "C:/crewAI/lib/crewai-tools", editable = true }
crewai-files = { path = "C:/crewAI/lib/crewai-files", editable = true }
crewai-devtools = { path = "C:/crewAI/lib/devtools", editable = true }
~~~

## MCP

crewAI 原生支持 Agent.mcps，可以配置 HTTP、SSE 或本地标准输入输出服务。配置类在 crewai.mcp 中，名称为 MCPServerHTTP、MCPServerSSE 和 MCPServerStdio。

HTTP 和 SSE 连接 Unity 等远端服务时，将实际服务地址、传输协议和认证配置写入对应工作流，并确保服务地址可访问。MCPServerStdio 会由 CrewAI 启动并管理配置的本地子进程，不需要预先手动启动。使用这些服务的智能体会通过该连接调用工具。CrewAI 的内置 MCP client 已包含在此 fork 中，常规 Agent.mcps 配置不需要额外安装 `mcp` Python SDK。某个 MCP server 或 crewai-tools 的可选工具若明确要求额外依赖，再按其文档安装到实际运行环境。

## 更新和分支维护

接入代码集中在 integrations/codex。全局技能链接指向这里，更新 fork 后直接使用更新后的文件。依赖版本变化时重新执行 install.ps1。

~~~powershell
git -C C:/crewAI pull --ff-only
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/crewAI/integrations/codex/install.ps1
~~~

合并官方更新时保留 integrations/codex 的自有改动。可以在 GitHub 使用 Sync fork，或通过单独的上游 remote 合并。提交前核对工作区，API 密钥存入已忽略的本地 .env。

## 验证

启动器与 Windows 安装器的测试可从仓库根目录运行。

~~~powershell
& 'C:/crewAI/.venv/Scripts/python.exe' -m unittest discover -s integrations/codex/tests -p 'test_*.py' -v
~~~

测试检查参数传递、SDK 脚本执行、配置优先级、中文和空格路径、退出码及技能链接安装。实际多智能体运行还应检查目标 API、工具连接与生成产物。
