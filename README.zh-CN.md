**[English](README.md)** | **中文**

# PR-Agent MCP Server

基于 MCP（Model Context Protocol）协议的 MCP 服务器，将 [pr-agent](https://github.com/Codium-ai/pr-agent) CLI 命令封装为 MCP 工具对外暴露，并集成 Gitea Webhook 实现 PR 自动评审。支持 SSE 与 StreamableHTTP 两种传输协议，可本地运行或通过 Docker 部署。

---

## 功能特性

- **MCP 工具暴露**：将 pr-agent 的 `review`、`describe`、`improve`、`ask`、`reflect`、`update_changelog`、`generate_labels` 等命令，以标准 MCP 工具形式提供给任意兼容客户端。
- **双传输协议**：SSE（`/sse`）与 StreamableHTTP（`/mcp`），通过 `--transport sse|streamable-http|both` 参数选择。
- **Gitea Webhook 集成**：当 Gitea 仓库有新 PR 被创建（opened）时，自动触发 review、describe、improve 操作，评审结果以评论形式回写到 PR。
- **HMAC 签名验证**：可选的 Webhook 签名校验，防止未授权请求，提升服务安全性。
- **配置自动注入**：启动时自动读取 `~/.secrets.toml` 中的凭据信息，以环境变量形式注入 pr-agent 子进程，无需在代码中硬编码任何敏感信息。

---

## 项目结构

```
pr-agent-mcp/
├── server.py            # MCP 服务主程序 & Webhook 处理器
├── run.ps1              # PowerShell 启动脚本（本地运行）
├── requirements.txt     # Python 依赖清单
├── Dockerfile           # Docker 多阶段构建镜像定义
├── docker-compose.yml   # Docker Compose 服务编排
├── push.ps1             # 构建并推送镜像到私有 registry
├── .dockerignore        # Docker 构建上下文排除清单
├── buggy_samples.py     # 故意包含缺陷的样本代码，用于测试 pr-agent 检出能力
├── test.http            # HTTP 测试请求文件（配合 VS Code REST Client 使用）
├── README.md            # 英文文档
├── README.zh-CN.md      # 中文文档（本文件）
└── .gitignore
```

---

## 环境要求

- **Docker + Docker Compose**（推荐）**或** Python 3.11+（依赖标准库 `tomllib`）
- Gitea 实例（Webhook 功能可选）
- 用户主目录下的 `~/.secrets.toml` 凭据文件（见下文）

---

## 配置凭据

在用户主目录下创建 `~/.secrets.toml`，填入 Git 平台和 LLM 的凭据：

```toml
[gitea]
url = "http://your-gitea-instance:3000"
token = "your-gitea-personal-access-token"

[openai]
key = "sk-your-openai-api-key"
```

> 支持其他 LLM 提供商，参考 pr-agent 官方文档配置对应的 section。
>
> 环境变量 `SECRETS_TOML_PATH` 可覆盖默认路径（`~/.secrets.toml`），Docker 镜像通过它定位挂载进来的凭据文件。

---

## Docker 部署（推荐）

### 1. 本地构建并启动

```powershell
docker compose up -d --build
```

该命令会：

1. 构建镜像（多阶段构建：在 venv 中安装 `pr-agent` 与 `mcp` 依赖，运行时阶段安装 `git`）。
2. 将你的用户主目录**只读挂载**到容器内 `/host-home`，使容器能够读取 `~/.secrets.toml`。
3. 将宿主机 `9000` 端口映射到容器 `9000` 端口。
4. 以 SSE + StreamableHTTP 双传输方式启动服务。

> 容器挂载的是 `${USERPROFILE}`（整个主目录）而非单个 `.secrets.toml` 文件。若挂载的宿主文件不存在，Docker 会创建一个**同名目录**而非文件，导致容器内报 `IsADirectoryError` —— 挂载父目录可避免此坑。

### 2. 推送镜像到私有 registry

```powershell
# 构建 + 打标签 + 推送（默认推送到 10.10.11.194:1000/pr-agent-mcp:latest）
.\push.ps1

# 推送到其他 registry / 指定版本号 / 跳过构建
.\push.ps1 -Registry "192.168.1.100:5000" -Tag "v1.0.0" -NoBuild
```

### 3. 在其他机器上运行（如测试机）

将 `docker-compose.yml` 拷贝到目标机器，并把 `build: .` 改为 `image: 10.10.11.194:1000/pr-agent-mcp:latest`，然后：

```powershell
docker pull 10.10.11.194:1000/pr-agent-mcp:latest
docker compose up -d
```

或不使用 compose 文件直接运行：

```powershell
docker run -d \
  --name pr-agent-mcp \
  -p 9000:9000 \
  -v $env:USERPROFILE:/host-home:ro \
  -e SECRETS_TOML_PATH=/host-home/.secrets.toml \
  --restart unless-stopped \
  10.10.11.194:1000/pr-agent-mcp:latest
```

### 容器管理

```powershell
# 查看日志
docker compose logs -f

# 停止并删除
docker compose down

# 重启
docker compose restart
```

---

## 本地运行（不使用 Docker）

### 1. 安装依赖

创建虚拟环境并安装服务依赖：

```powershell
python -m venv mcp_env
mcp_env\Scripts\activate
pip install -r requirements.txt
```

> `requirements.txt` 只包含 `mcp`（MCP 框架）。**pr-agent 不是本服务的 Python 依赖** —— 服务通过 `server.py` 中配置的路径（或环境变量 `PR_AGENT_EXE`）以 subprocess 方式调用它。请确保机器上已安装 pr-agent。

### 2.（可选）配置 Webhook 密钥

在 `server.py` 中设置 `WEBHOOK_SECRET`，值需与 Gitea Webhook 中填写的 Secret 保持一致。
留空则跳过签名验证（**不建议在生产环境使用**）。

### 3. 启动服务

```powershell
.\run.ps1
```

或直接执行：

```powershell
python server.py
python server.py --transport sse               # 仅 SSE
python server.py --transport streamable-http   # 仅 StreamableHTTP
```

启动成功后，控制台将输出：

```
Starting PR-Agent MCP Server on 0.0.0.0:9000
SSE endpoint:          http://0.0.0.0:9000/sse
StreamableHTTP endpoint: http://0.0.0.0:9000/mcp
Webhook endpoint:      http://0.0.0.0:9000/webhook
pr-agent path:         /app/venv/bin/pr-agent
INFO:     Uvicorn running on http://0.0.0.0:9000 (Press CTRL+C to quit)
```

---

## 服务端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/sse` | GET | MCP SSE 连接端点，供 AI Agent / IDE 接入使用 |
| `/mcp` | POST | MCP StreamableHTTP 端点 |
| `/messages/` | POST | MCP 消息传输端点（SSE 协议配套） |
| `/webhook` | POST | Gitea Webhook 接收端点，触发自动 PR 评审 |

---

## MCP 工具列表

| 工具名 | 说明 |
|--------|------|
| `review_pr` | 对 PR 进行代码审查，生成摘要及具体改进建议 |
| `describe_pr` | 根据 PR 内容自动生成或更新 PR 标题与描述 |
| `improve_code` | 以 PR 评论形式给出代码改进建议，可直接提交 |
| `ask_question` | 针对 PR 内容提出问题 |
| `reflect` | 向 PR 作者提出关于代码变更的问题 |
| `update_changelog` | 根据 PR 内容自动更新变更日志 |
| `generate_labels` | 根据 PR 内容自动生成标签 |

---

## 接入 AI Agent / IDE

在支持 MCP 协议的客户端（如 Qoder、Cursor 等）中添加远程 MCP Server：

```json
{
  "mcpServers": {
    "pr-agent": {
      "url": "http://<服务器IP>:9000/sse"
    }
  }
}
```

连接后即可调用上述所有工具。

---

## 配置 Gitea Webhook（自动评审）

1. 进入 Gitea 仓库 → **Settings → Webhooks → Add Webhook**
2. 填写配置：

| 配置项 | 值 |
|--------|-----|
| Target URL | `http://<服务器IP>:9000/webhook` |
| HTTP Method | `POST` |
| Content Type | `application/json` |
| Secret | 与 `server.py` 中 `WEBHOOK_SECRET` 一致 |
| Events | **Pull Requests** → **Opened** |

3. 保存后，每当有新 PR 被创建，服务将自动在后台执行 `review` → `describe` → `improve`，并将结果以评论形式发布到 PR。

---

## 架构说明

```
                          ┌─────────────────────────────────────────────┐
                          │        pr-agent-mcp 服务 (端口 9000)         │
                          │                                             │
  ┌──────────┐   SSE      │   ┌─────────────┐   subprocess   ┌────────┐│
  │ AI Agent │ ──────────►│   │  FastMCP    │ ─────────────► │pr-agent││
  │  / IDE   │ ◄──────────│   │  SSE Server │   stdout/stderr│  CLI   ││
  └──────────┘   result   │   └─────────────┘                └────────┘│
                          │         ▲                                   │
  ┌──────────┐  HTTP      │         │ /webhook                          │
  │  Gitea   │ ──────────►│   ┌─────┴────────┐                         │
  │ Webhook  │            │   │ Webhook Route│──► asyncio.create_task  │
  └──────────┘            │   └──────────────┘     (后台异步执行)       │
                          └─────────────────────────────────────────────┘
```

**两条触发路径：**

| 路径 | 触发方式 | 说明 |
|------|---------|------|
| MCP Tool Call | Agent / IDE 主动调用 | 通过 `/sse` 端点建立连接，按需调用具体工具 |
| Webhook | Gitea PR 事件驱动 | PR opened 时自动触发 review/describe/improve |

---

## 测试

### Webhook 端点测试

使用项目内置的 `test.http` 文件，配合 VS Code REST Client 插件，可直接发送测试请求验证 Webhook 端点是否正常工作。

### pr-agent 检出能力测试

`buggy_samples.py` 包含多个类别的故意缺陷（安全漏洞、逻辑错误、并发问题、错误处理缺陷等），可用于评估 pr-agent 代码审查的检出覆盖率。

---

## 许可证

私有 — 仅限内部使用。
