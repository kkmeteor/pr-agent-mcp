# PR-Agent MCP Server

将 [pr-agent](https://github.com/Codium-ai/pr-agent) CLI 能力通过标准 MCP 协议暴露为可远程调用的工具服务，供内网 Agent / IDE / CI 等调用。

---

## 目录

- [背景与动机](#背景与动机)
- [整体架构](#整体架构)
- [设计思路](#设计思路)
- [技术选型](#技术选型)
- [暴露的 MCP 工具](#暴露的-mcp-工具)
- [Webhook 自动评审](#webhook-自动评审)
- [配置说明](#配置说明)
- [快速启动](#快速启动)
- [调用示例](#调用示例)

---

## 背景与动机

pr-agent 是一个强大的 AI 驱动代码审查工具，支持 review、describe、improve 等多种 PR 分析命令。但它本身是一个 CLI 程序，只能通过命令行或 CI 脚本调用，无法直接被 AI Agent、IDE 插件或其他服务以标准协议调用。

**我们的目标：** 构建一个稳定运行的后台服务，将 pr-agent 的所有能力包装为标准 MCP 工具，通过 StreamableHTTP / SSE 端点暴露给内网任何支持 MCP 协议的客户端。

---

## 整体架构

```
                        ┌─────────────────────────────────────────────┐
                        │          pr-agent-mcp 服务 (9000端口)         │
                        │                                             │
  ┌──────────┐   MCP    │   ┌─────────────┐   subprocess   ┌────────┐ │
  │ AI Agent │ ───────► │   │  FastMCP    │ ─────────────► │pr-agent│ │
  │   /IDE   │ ◄─────── │   │  Server     │   stdout/stderr│  CLI   │ │
  └──────────┘  result  │   └─────────────┘                └────────┘ │
                        │         ▲                                   │
  ┌──────────┐  HTTP    │         │ /webhook                          │
  │  Gitea   │ ───────► │   ┌─────┴────────┐                         │
  │ Webhook  │          │   │ Webhook Route │──► asyncio.create_task  │
  └──────────┘          │   └──────────────┘     (后台异步执行)        │
                        └─────────────────────────────────────────────┘
```

**两条触发路径：**

| 路径 | 触发方式 | 说明 |
|------|---------|------|
| MCP Tool Call | Agent / IDE 主动调用 | 通过 `/mcp`（StreamableHTTP）或 `/sse`（SSE）端点连接，调用具体工具 |
| Webhook | Gitea PR 事件驱动 | PR opened 时 Gitea POST `/webhook`，后台自动执行 review/describe/improve |

---

## 设计思路

### 1. 为什么选择 MCP 远程传输而非 stdio？

| 方案 | 适用场景 | 缺点 |
|------|---------|------|
| stdio | 本地 IDE 插件，一对一 | 不支持远程调用，无法多客户端共享 |
| **StreamableHTTP / SSE** | **内网服务，多客户端共享** | **需要独立部署，需保持进程常驻** |

MCP 协议提供两种远程传输方式，本服务默认同时启用：
- **StreamableHTTP**（`/mcp`）— 新一代推荐传输，基于 POST 的 JSON-RPC + GET 的 SSE 流
- **SSE**（`/sse`）— 兼容旧版客户端的 Server-Sent Events 传输

两种方式共同支持：
- 多个 Agent / IDE 同时连接
- 跨机器远程调用
- 内网服务化部署

### 2. 为什么用 subprocess 调用 CLI 而非直接 import pr-agent？

pr-agent 内部架构复杂，直接 import 存在以下问题：
- 大量全局配置和 async 上下文，进程内多次调用易互相干扰
- 配置加载依赖 dynaconf，环境变量污染难以隔离
- 版本升级时 API 可能变动

**通过 subprocess 调用 CLI 的优势：**
- 每次调用是独立进程，零状态干扰
- 通过环境变量注入配置，完全隔离
- CLI 接口稳定，版本兼容性更好

### 3. 配置注入机制

pr-agent 依赖 `.secrets.toml` 存放 API Key 和 Git Token。服务启动时：

```
~/.secrets.toml
       │
       ▼ 读取并解析
_build_pr_agent_env()
       │
       ▼ 转换为 dynaconf 格式
SECTION__KEY=VALUE（环境变量）
       │
       ▼ 注入子进程
subprocess env
```

这样 pr-agent 子进程无需访问 `.secrets.toml` 文件本身，配置通过环境变量完整传递。

---

## 技术选型

| 组件 | 选型 | 说明 |
|------|------|------|
| MCP 框架 | `mcp[cli]` (官方 SDK) | 原生支持 StreamableHTTP / SSE 传输，FastMCP 提供简洁工具注册 API |
| HTTP 服务器 | `uvicorn` + `starlette` | 高性能 ASGI 服务器，MCP 原生支持 |
| 子进程管理 | `asyncio.create_subprocess_exec` | 异步非阻塞，支持超时控制 |
| 配置读取 | `tomllib` (Python 3.11+) | 标准库，无需额外依赖 |
| Webhook 路由 | `@mcp.custom_route` | 复用 FastMCP 的 starlette 路由，无需额外框架 |

---

## 暴露的 MCP 工具

| 工具名 | 参数 | 对应 CLI 命令 |
|--------|------|--------------|
| `review_pr` | `pr_url` | `pr-agent --pr_url=<url> review` |
| `describe_pr` | `pr_url` | `pr-agent --pr_url=<url> describe` |
| `improve_code` | `pr_url`, `extended=False` | `pr-agent --pr_url=<url> improve [--extended]` |
| `ask_question` | `pr_url`, `question` | `pr-agent --pr_url=<url> ask "<question>"` |
| `reflect` | `pr_url` | `pr-agent --pr_url=<url> reflect` |
| `update_changelog` | `pr_url` | `pr-agent --pr_url=<url> update_changelog` |
| `generate_labels` | `pr_url` | `pr-agent --pr_url=<url> generate_labels` |

---

## Webhook 自动评审

服务同时提供 `/webhook` HTTP 端点，可配置到 Gitea 仓库的 Webhook 设置中。

**触发条件：** 当 PR 被 **opened**（新创建）时自动触发。

**执行动作（按顺序）：**
1. `review` — 生成 PR 审查意见
2. `describe` — 更新 PR 标题和描述
3. `improve` — 生成代码改进建议

**安全：** 支持 Gitea HMAC-SHA256 签名验证，通过 `WEBHOOK_SECRET` 配置。

**Gitea Webhook 配置示例：**
```
Payload URL:     http://<your-server>:9000/webhook
HTTP Method:     POST
Content Type:    application/json
Secret:          <与 WEBHOOK_SECRET 保持一致>
Events:          Pull Requests
```

---

## 配置说明

### 环境变量 / 常量（server.py 顶部）

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PR_AGENT_EXE` | `C:\...\pr-agent.exe` | pr-agent CLI 可执行文件路径 |
| `SUBPROCESS_TIMEOUT` | `300` | 子进程超时（秒） |
| `HOST` | `0.0.0.0` | 监听地址 |
| `PORT` | `9000` | 监听端口 |
| `WEBHOOK_SECRET` | `""`（空，不验证） | Gitea Webhook HMAC 密钥 |
| `AUTO_ACTIONS` | `["review","describe","improve"]` | Webhook 触发时自动执行的动作 |

### 配置文件

服务启动时读取 `~/.secrets.toml`，将其转换为 pr-agent 所需的环境变量格式注入子进程。

示例 `.secrets.toml`：

```toml
[openai]
key = "sk-..."

[gitea]
url = "http://10.10.11.52:3000"
token = "your-gitea-token"

[config]
model = "openai/gpt-4"
git_provider = "gitea"
```

---

## 快速启动

### 前提条件

- Python 3.11+ 环境（已安装 `pr-agent`、`mcp[cli]`、`uvicorn`）
- `~/.secrets.toml` 配置文件已就绪

### 启动服务

```powershell
cd c:\Code\pr-agent-mcp
.\run.ps1
```

默认以 `both` 模式启动（同时启用 StreamableHTTP + SSE）。也可指定单一传输方式：

```powershell
.\run.ps1 -Transport sse              # 仅 SSE
.\run.ps1 -Transport streamable-http  # 仅 StreamableHTTP
.\run.ps1 -Transport both             # 两者都启用（默认）
```

或直接运行：

```powershell
& "C:\path\to\pr_agent_env\Scripts\python.exe" server.py --transport both
```

启动成功后控制台输出：

```
Starting PR-Agent MCP Server on 0.0.0.0:9000
Transport:       both
SSE endpoint:            http://0.0.0.0:9000/sse
StreamableHTTP endpoint: http://0.0.0.0:9000/mcp
Webhook endpoint:        http://0.0.0.0:9000/webhook
Auto actions:    review, describe, improve
pr-agent path:   C:\...\pr-agent.exe
INFO:     Uvicorn running on http://0.0.0.0:9000 (Press CTRL+C to quit)
```

### 验证服务

```python
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async def test():
    async with streamablehttp_client("http://localhost:9000/mcp") as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools = await session.list_tools()
            for t in tools.tools:
                print(t.name)

asyncio.run(test())
```

---

## 调用示例

### 1. AI Agent 调用（MCP 协议）

Agent 连接 `http://<server>:9000/mcp`，调用 `review_pr` 工具：

```json
{
  "name": "review_pr",
  "arguments": {
    "pr_url": "http://10.10.11.52:3000/owner/repo/pulls/42"
  }
}
```

### 2. IDE 插件接入

在支持 MCP 的 IDE（如 Qoder）中，添加远程 MCP Server：

```json
{
  "pr-agent": {
    "url": "http://<server-ip>:9000/mcp"
  }
}
```

### 3. Webhook 触发（Gitea）

在 Gitea 仓库 Settings → Webhooks 中添加：

```
Payload URL:  http://<server-ip>:9000/webhook
Events:       Pull Requests → Opened
```

PR 被创建时，服务自动在后台执行 review/describe/improve，结果以评论形式发布到 PR。

---

## 文件结构

```
c:\Code\pr-agent-mcp\
├── server.py   # MCP Server 主程序（工具注册 + Webhook 路由）
├── run.ps1     # Windows PowerShell 启动脚本（支持 -Transport 参数）
└── README.md   # 本文档
```