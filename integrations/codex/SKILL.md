---
name: crewai
description: 使用本机 crewAI fork 创建、运行和修改多智能体工作流。适用于用户要求 crewAI 团队协作、游戏策划与程序分工、任务依赖或各智能体使用不同模型的工作。
---

# CrewAI 多智能体工作流

通过本技能目录的 scripts/run.py 使用对应 fork 的 Python 环境。安装器将此目录链接到 Codex 的全局 skills/crewai，文件随 fork 更新。

## 定位与启动

先将本技能路径解析为实际目录，其上两级是仓库根目录。检查仓库 .venv/Scripts/python.exe 和技能 scripts/run.py。缺少环境时运行本技能的 install.ps1。安装与维护说明见 [README.md](README.md)。

普通游戏工程、代码库或策划文件夹可以直接作为工作目录。对于新工作流，按用户任务创建 Python 脚本，使用 crewai 的 Agent、Task、Crew 或 Flow，并通过 SDK 入口运行。以下占位路径应换为本机实际路径。

~~~powershell
& '<仓库>/.venv/Scripts/python.exe' '<技能>/scripts/run.py' --project '<工作目录>' --python '<工作流.py>' -- '<脚本参数>'
~~~

相对工作流脚本路径以 --project 为基准。--project 和 --env-file 的相对路径以启动命令时所在目录为基准。工作流生成的相对路径产物写入 --project。

已有 CrewAI 项目可以使用原生 CLI，-- 后的参数完整传递。启动器会先用此 fork 的 .venv 加载 CLI。CLI 随后按项目的 pyproject.toml、锁文件和工作目录处理项目运行环境，项目脚本通常由 uv run 在项目环境中执行。

~~~powershell
& '<仓库>/.venv/Scripts/python.exe' '<技能>/scripts/run.py' --project '<CrewAI 项目>' -- run --inputs '{"topic":"本次任务"}'
~~~

原生 CLI 根据项目的 pyproject.toml 和锁文件执行，项目运行环境由 CLI 的 uv run 逻辑决定。独立项目绑定此 fork 的方式见 README。run --definition 专用于声明式 Flow，JSON Crew 的定义路径写在 [tool.crewai].definition。

## 模型与配置

启动器加载仓库根 .env，也可用 --env-file 指定替代默认文件。当前进程环境覆盖默认文件，工作目录 .env 优先级最高。已有项目沿用自身配置。

OpenAI-compatible 连接使用 OPENAI_API_KEY、OPENAI_BASE_URL、OPENAI_MODEL_NAME。密钥通过环境变量读取。使用已保存的连接配置，展示连接状态时隐藏密钥。

为每个 Agent 分别创建 LLM。第三方兼容接口显式使用 provider="openai" 和 custom_openai=True，并保留供应商的原始模型 ID。Python 中可为不同 LLM 分别指定 api_key、base_url、model、api 和 reasoning_effort。api 取供应商支持的 responses 或 completions。根 .env 内的连接备注可记录该服务使用的协议。

需要列出可选模型时，使用该连接的 base URL 和凭据请求 /models，并从返回数据读取真实模型 ID。先保留已有配置，遇到服务错误时报告具体错误，再依据用户已选模型或供应商信息继续。

Codex 主对话和 CrewAI 的 LLM 分别配置。CrewAI 智能体的请求使用各自 API 连接和供应商额度。

## 执行工作流

根据用户目标划分角色、任务依赖和交付文件。复用已有项目的工作流、工具和保存点。顺序任务通过 context 传递前置输出，独立任务可按 CrewAI 原生机制并发。需要真实文件读写、搜索或程序执行时，为 Agent 配置相应工具，并使用用户指定的路径。

新脚本使用 fork 的 SDK 入口，直接调用 Crew.kickoff 或 Flow.kickoff。模型配置从环境读取，输出文件在工作目录内定位。该入口复用 fork 的依赖环境，适用于普通目录中的工作流。

需要 MCP 时，在 CrewAI Agent.mcps 配置连接。相关配置类是 crewai.mcp 中的 MCPServerHTTP、MCPServerSSE 和 MCPServerStdio。HTTP 和 SSE 连接要求远端服务地址可访问。MCPServerStdio 会由 CrewAI 启动并管理配置的子进程，不需要预先手动启动。Codex 可用的 MCP 连接与 CrewAI Agent 的 MCP 配置分别管理。

运行后跟踪进程到结束，将角色进展、工具操作、错误与产物反馈给用户。失败时检查退出码和日志并修复可恢复的问题。交付前检查生成文件和用户要求，区分已完成、验证范围及仍需外部条件的部分。
