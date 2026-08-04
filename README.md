**English** | **[中文](README.zh-CN.md)**

# PR-Agent MCP SSE Server

A MCP (Model Context Protocol) SSE server that exposes [pr-agent](https://github.com/Codium-ai/pr-agent) CLI commands as MCP tools, with optional Gitea webhook integration for automatic PR review.

## Features

- **MCP Tools**: Expose pr-agent commands (`review`, `describe`, `improve`, `ask`, `reflect`, `update_changelog`, `generate_labels`) as MCP tools via SSE transport.
- **Gitea Webhook**: Automatically trigger review, describe, and improve actions when a new PR is opened in Gitea.
- **HMAC Signature Verification**: Optional webhook signature validation for security.
- **Config Injection**: Automatically loads credentials from `~/.secrets.toml` and injects them into the pr-agent subprocess environment.

## Project Structure

```
pr-agent-mcp/
├── server.py            # Main MCP SSE server and webhook handler
├── run.ps1              # PowerShell startup script
├── requirements.txt     # Python dependencies
├── buggy_samples.py     # Intentional bug samples for pr-agent testing
├── test.http            # HTTP test requests (VS Code REST Client / similar)
├── README.md
├── README.zh-CN.md
└── .gitignore
```

## Prerequisites

- Python 3.11+ (uses `tomllib`)
- pr-agent installed in a virtual environment
- Gitea instance (for webhook integration, optional)

## Setup

### 1. Install dependencies

Create a virtual environment and install server dependencies:

```powershell
python -m venv mcp_env
mcp_env\Scripts\activate
pip install -r requirements.txt
```

> `requirements.txt` only contains `mcp` (the MCP framework). **pr-agent is NOT a Python dependency of this server** — it is called as a subprocess via the path configured in `server.py`. Make sure pr-agent is already installed somewhere on the machine.

### 2. Configure credentials

Create `~/.secrets.toml` with your provider and LLM credentials:

```toml
[gitea]
url = "http://your-gitea-instance:3000"
token = "your-gitea-personal-access-token"

[openai]
key = "sk-your-openai-api-key"
```

### 3. Update paths in `server.py`

Edit the following constants at the top of `server.py` to match your environment:

```python
PR_AGENT_EXE = r"C:\path\to\pr_agent_env\Scripts\pr-agent.exe"
HOST = "0.0.0.0"
PORT = 9000
```

### 4. (Optional) Configure webhook secret

Set `WEBHOOK_SECRET` in `server.py` to the same secret configured in your Gitea webhook settings. Leave it empty to disable signature verification (not recommended for production).

## Usage

### Start the server

```powershell
.\run.ps1
```

Or directly:

```powershell
python server.py
```

### Endpoints

| Endpoint    | Method | Description                                      |
|-------------|--------|--------------------------------------------------|
| `/sse`      | GET    | MCP SSE connection endpoint for AI clients       |
| `/messages/`| POST   | MCP message transport                            |
| `/webhook`  | POST   | Gitea webhook receiver for auto PR review        |

### MCP Tools

| Tool               | Description                                                    |
|--------------------|----------------------------------------------------------------|
| `review_pr`        | Review a PR: summary and specific suggestions                 |
| `describe_pr`      | Generate or update PR title and description                   |
| `improve_code`     | Suggest code improvements as PR comments                      |
| `ask_question`     | Ask a question about the PR                                   |
| `reflect`          | Ask the PR author questions about the PR                      |
| `update_changelog` | Update the changelog based on PR contents                     |
| `generate_labels`  | Generate labels for the PR                                    |

### Gitea Webhook Setup

1. In your Gitea repository, go to **Settings → Webhooks → Add Webhook**.
2. Set the target URL to `http://<your-server>:9000/webhook`.
3. Set the HTTP method to `POST` and content type to `application/json`.
4. Optionally set a secret (must match `WEBHOOK_SECRET` in `server.py`).
5. Select the **Pull Request** event with the **Opened** action.

When a PR is opened, the server will automatically run `review`, `describe`, and `improve` actions and post results as PR comments.

## Testing

Use the included `test.http` file with VS Code REST Client or a similar HTTP client to manually test the webhook endpoint.

`buggy_samples.py` contains intentional bugs across multiple categories (security, logic, concurrency, error handling) for testing pr-agent's code review detection capabilities.

## License

Private — internal use only.
