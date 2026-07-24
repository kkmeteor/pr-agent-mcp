# PR-Agent MCP SSE Server

## 概述

在 `c:\Code\pr-agent-mcp` 创建一个基于 SSE 的 MCP 后台服务，直接在宿主机 `pr_agent_env` 虚拟环境中运行，监听 `0.0.0.0:9000`，暴露标准 `/sse` 端点供内网其他 agent/service 调用。

## 架构

```
[Agent/Service] --SSE--> http://<host>:9000/sse --tool call--> [MCP SSE Server] --subprocess--> [pr-agent CLI]
                                                                    (pr_agent_env)
```

## 项目文件结构

```
c:\Code\pr-agent-mcp\
├── server.py          # MCP SSE Server 主程序
└── run.ps1            # Windows 启动脚本（激活 venv 并运行 server.py）
```

## 步骤

### 1. 安装依赖到 pr_agent_env

```powershell
& "C:\Users\tengfei.ma\pr_agent_env\Scripts\pip.exe" install "mcp[cli]" uvicorn
```

`pr-agent` 已安装在 `pr_agent_env`，无需重复安装。

### 2. 创建 `server.py`

核心设计：
- 使用 `mcp.server.fastmcp.FastMCP` 创建 Server 实例
- 通过 `starlette` + `uvicorn` 提供 SSE HTTP 端点
- 监听 `0.0.0.0:9000`，路径 `/sse`（SSE 连接）和 `/messages/`（消息接收）
- 通过 `asyncio.create_subprocess_exec` 调用同 venv 下的 `pr-agent.exe`

暴露的工具：

| 工具名 | 参数 | 对应 CLI |
|--------|------|----------|
| `review_pr` | `pr_url: str` | `pr-agent --pr_url=<url> review` |
| `describe_pr` | `pr_url: str` | `pr-agent --pr_url=<url> describe` |
| `improve_code` | `pr_url: str, extended: bool=False` | `pr-agent --pr_url=<url> improve [--extended]` |
| `ask_question` | `pr_url: str, question: str` | `pr-agent --pr_url=<url> ask "<question>"` |
| `reflect` | `pr_url: str` | `pr-agent --pr_url=<url> reflect` |
| `update_changelog` | `pr_url: str` | `pr-agent --pr_url=<url> update_changelog` |
| `generate_labels` | `pr_url: str` | `pr-agent --pr_url=<url> generate_labels` |

关键实现：
- 统一私有函数 `_run_pr_agent(args: list[str]) -> str` 执行子进程
- pr-agent 路径：`C:\Users\tengfei.ma\pr_agent_env\Scripts\pr-agent.exe`
- 子进程超时：300 秒
- 合并捕获 stdout + stderr 返回

### 3. 创建 `run.ps1` 启动脚本

```powershell
# 使用 pr_agent_env 的 Python 直接运行
& "C:\Users\tengfei.ma\pr_agent_env\Scripts\python.exe" "$PSScriptRoot\server.py"
```

### 4. 注册到 Qoder MCP 配置

在 `C:\Users\tengfei.ma\AppData\Roaming\QoderCN\SharedClientCache\extension\local\mcp.json` 的 `mcpServers` 中新增：

```json
"pr-agent": {
    "identifier": "<新生成 UUID>",
    "command": "",
    "args": null,
    "url": "http://localhost:9000/sse",
    "disabled": false,
    "source": "user",
    "description": "PR-Agent MCP SSE Server - 调用本地 pr-agent CLI",
    "timeout": 300
}
```

同时在 `C:\Users\tengfei.ma\AppData\Roaming\QoderCN\SharedClientCache\mcp.json` 中添加：

```json
"pr-agent": {
    "url": "http://localhost:9000/sse"
}
```

### 5. 启动与验证

```powershell
# 启动服务
cd c:\Code\pr-agent-mcp
& "C:\Users\tengfei.ma\pr_agent_env\Scripts\python.exe" server.py
```

验证步骤：
1. 启动后控制台输出 `Uvicorn running on http://0.0.0.0:9000`
2. 浏览器访问 `http://localhost:9000/sse` 确认 SSE 连接建立
3. 在 Qoder 中重启 MCP，确认 `pr-agent` Server 上线
4. 调用 `review_pr` 工具测试

## 前置条件

- `pr_agent_env` 中 pr-agent 的 `.secrets.toml` 配置文件需已就绪（LLM API Key、Git 平台 Token）
- 该文件位于 `C:\Users\tengfei.ma\pr_agent_env\Lib\site-packages\pr_agent\settings\.secrets.toml`
