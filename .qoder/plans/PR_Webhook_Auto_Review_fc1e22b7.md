# PR Webhook 自动审核

## 方案概述

在现有 MCP SSE 服务 (`server.py`) 中，新增一个 HTTP Webhook 端点 `/webhook`，接收 Gitea 的 `pull_request` 事件。当 PR 被打开（action=opened）时，自动依次执行 review、describe、improve，结果由 pr-agent 自动评论到 PR 上，同时记录到服务端日志。

## 实现步骤

### 1. 新增 Starlette HTTP 路由和 Webhook 处理逻辑

修改 `server.py`：

- 导入 `starlette.routing.Route`、`starlette.requests.Request`、`starlette.responses.Response`
- 新增配置项：
  - `WEBHOOK_SECRET`: Gitea Webhook 签名密钥（可选，用于安全校验）
  - `AUTO_ACTIONS`: 自动触发的操作列表，默认 `["review", "describe", "improve"]`
- 新增 `_verify_signature(body, signature, secret)` 函数：校验 Gitea 发送的 `X-Gitea-Signature` HMAC-SHA256 签名
- 新增 `handle_webhook(request)` 异步函数：
  1. 读取请求体，校验签名（如果配置了 secret）
  2. 解析 JSON，检查 `X-Gitea-Event` 头是否为 `pull_request`
  3. 检查 `action` 是否为 `opened`
  4. 从 payload 中提取 PR URL（`pull_request.html_url`）
  5. 在后台任务中依次调用 `_run_pr_agent` 执行 review、describe、improve
  6. 所有输出记录到日志
- 将 `/webhook` 路由注册到 MCP 的 Starlette app 的额外路由中

### 2. 将 HTTP 路由挂载到 FastMCP

FastMCP 底层使用 Starlette，可以通过 `mcp.settings` 或直接操作底层 app 来添加额外路由：
- 使用 `mcp.sse_app()` 获取 Starlette app 实例，或通过自定义 lifespan 添加路由
- 将 `/webhook` POST 路由挂载上去

### 3. 更新 run.ps1 启动脚本

在启动信息中打印 Webhook URL：`http://0.0.0.0:9000/webhook`

### 4. Gitea 侧配置说明（手动操作，不涉及代码）

用户需要在 Gitea 仓库设置中添加 Webhook：
- 目标 URL: `http://<server-ip>:9000/webhook`
- HTTP 方法: POST
- 内容类型: application/json
- Secret: 与 `WEBHOOK_SECRET` 一致
- 触发事件: 勾选 "Pull Request"（或选择"自定义"仅勾选 pull_request）

## 关键文件

- `c:\Code\pr-agent-mcp\server.py` — 主要修改文件
- `c:\Code\pr-agent-mcp\run.ps1` — 更新启动提示信息

## 注意事项

- pr-agent CLI 本身会通过 Gitea API 将审核结果作为评论发布到 PR 上，因此"评论到 PR"不需要额外实现
- Webhook 处理使用后台任务，避免阻塞 Gitea 的回调（Gitea 有超时机制）
- 签名校验是可选的，但建议配置以提高安全性
