"""
PR-Agent MCP Server
Exposes pr-agent CLI commands as MCP tools via SSE and/or StreamableHTTP transport.
Run with: python server.py [--transport sse|streamable-http|both]
"""

import argparse

import asyncio
import hashlib
import hmac
import json
import logging
import os
import sys
import tomllib
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PR_AGENT_EXE = os.environ.get(
    "PR_AGENT_EXE",
    r"C:\Users\kkmet\env_pr_agent\Scripts\pr-agent.exe",
)
SUBPROCESS_TIMEOUT = 300  # seconds

HOST = "0.0.0.0"
PORT = 9000

# Webhook configuration
# Set WEBHOOK_SECRET to the same secret configured in Gitea webhook settings.
# Leave empty to disable signature verification (not recommended for production).
WEBHOOK_SECRET = ""
# Actions to auto-trigger when a PR is opened
AUTO_ACTIONS = ["review", "describe", "improve"]

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("pr-agent-mcp")

# ---------------------------------------------------------------------------
# Load pr-agent config from ~/.secrets.toml
# ---------------------------------------------------------------------------
# Allow override via env var (useful in Docker where the file is bind-mounted
# from the host's home directory to a different container path).
_SECRETS_TOML_PATH = Path(os.environ.get("SECRETS_TOML_PATH", str(Path.home() / ".secrets.toml")))


def _build_pr_agent_env() -> dict[str, str]:
    """
    Read ~/.secrets.toml and convert it to dynaconf-compatible environment
    variables (SECTION__KEY format). This ensures pr-agent subprocess picks up
    the correct git_provider, gitea URL/token, openai key, etc.

    Existing environment variables are NOT overridden — shell-level env vars
    always take precedence over .secrets.toml values.
    """
    env = os.environ.copy()
    if not _SECRETS_TOML_PATH.exists():
        logger.warning("Secrets file not found: %s", _SECRETS_TOML_PATH)
        return env
    if _SECRETS_TOML_PATH.is_dir():
        logger.error(
            "Secrets path is a directory (expected a file): %s\n"
            "This usually happens when Docker bind-mounts a non-existent host file. "
            "Ensure the .secrets.toml file exists on the host before starting the container.",
            _SECRETS_TOML_PATH,
        )
        return env

    try:
        with open(_SECRETS_TOML_PATH, "rb") as f:
            data = tomllib.load(f)

        loaded = 0
        skipped = 0
        injected_keys: list[str] = []
        for section, values in data.items():
            if not isinstance(values, dict):
                continue
            for key, value in values.items():
                env_key = f"{section.upper()}__{key.upper()}"
                if env_key in os.environ:
                    skipped += 1
                    continue
                # Serialize: use JSON for complex types, plain str for primitives
                if isinstance(value, (list, dict)):
                    env[env_key] = json.dumps(value)
                elif isinstance(value, bool):
                    env[env_key] = str(value).lower()
                else:
                    env[env_key] = str(value)
                loaded += 1
                # Log key with masked value for debugging
                raw = str(value)
                masked = raw[:4] + "***" + raw[-2:] if len(raw) > 8 else "***"
                injected_keys.append(f"  {env_key} = {masked}")

        logger.info(
            "Loaded %d config entries from %s (%d skipped, already in env)",
            loaded, _SECRETS_TOML_PATH, skipped,
        )
        if injected_keys:
            logger.info("Injected env vars:\n%s", "\n".join(injected_keys))

        # Also log what was skipped (already present in shell env)
        skipped_keys = [
            f"{s.upper()}__{k.upper()}"
            for s, vals in data.items()
            if isinstance(vals, dict)
            for k in vals
            if f"{s.upper()}__{k.upper()}" in os.environ
        ]
        if skipped_keys:
            logger.info("Skipped (already in shell env): %s", skipped_keys)

    except Exception:
        logger.exception("Failed to load secrets from %s", _SECRETS_TOML_PATH)

    return env


_PR_AGENT_ENV: dict[str, str] | None = None


# Set to True during debugging to rebuild env on every call
_DEBUG_REBUILD_ENV = True


def _get_pr_agent_env() -> dict[str, str]:
    """Lazily build and cache the pr-agent environment.
    When _DEBUG_REBUILD_ENV is True, rebuild on every call."""
    global _PR_AGENT_ENV
    if _PR_AGENT_ENV is None or _DEBUG_REBUILD_ENV:
        _PR_AGENT_ENV = _build_pr_agent_env()
    return _PR_AGENT_ENV

# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    name="pr-agent",
    instructions=(
        "This server exposes pr-agent CLI commands as MCP tools. "
        "Use these tools to review, describe, improve, or ask questions about pull requests."
    ),
    host=HOST,
    port=PORT,
    sse_path="/sse",
    message_path="/messages/",
    streamable_http_path="/mcp",
)


# ---------------------------------------------------------------------------
# Helper: run pr-agent subprocess
# ---------------------------------------------------------------------------
async def _run_pr_agent(args: list[str]) -> str:
    """
    Execute pr-agent.exe with the given arguments and return combined output.

    Args:
        args: CLI arguments, e.g. ["--pr_url=http://...", "review"]

    Returns:
        Combined stdout+stderr output as a string.
    """
    cmd = [PR_AGENT_EXE] + args
    logger.info("Executing: %s", " ".join(cmd))

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=_get_pr_agent_env(),
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=SUBPROCESS_TIMEOUT,
        )

        output_parts = []
        if stdout:
            decoded = stdout.decode("utf-8", errors="replace")
            output_parts.append(decoded)
        if stderr:
            decoded = stderr.decode("utf-8", errors="replace")
            output_parts.append(f"[STDERR]\n{decoded}")

        output = "\n".join(output_parts) if output_parts else "(no output)"

        if process.returncode != 0:
            logger.warning(
                "pr-agent exited with code %d. Output:\n%s",
                process.returncode,
                output[:2000],
            )
            return f"[EXIT CODE {process.returncode}]\n{output}"

        logger.info("pr-agent completed successfully. Output length: %d chars", len(output))
        return output

    except asyncio.TimeoutError:
        logger.error("pr-agent timed out after %d seconds", SUBPROCESS_TIMEOUT)
        return f"[TIMEOUT] pr-agent did not complete within {SUBPROCESS_TIMEOUT} seconds."

    except FileNotFoundError:
        msg = f"pr-agent executable not found at: {PR_AGENT_EXE}"
        logger.error(msg)
        return f"[ERROR] {msg}"

    except Exception as exc:
        logger.exception("Unexpected error running pr-agent")
        return f"[ERROR] {type(exc).__name__}: {exc}"


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def review_pr(pr_url: str) -> str:
    """
    Review a pull request: provide a summary and specific suggestions for improvement.

    Args:
        pr_url: Full URL of the pull request, e.g.
                "http://10.10.11.52:3000/owner/repo/pulls/1"
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "review"])


@mcp.tool()
async def describe_pr(pr_url: str) -> str:
    """
    Generate or update the PR title and description based on the PR's contents.

    Args:
        pr_url: Full URL of the pull request.
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "describe"])


@mcp.tool()
async def improve_code(pr_url: str, extended: bool = False) -> str:
    """
    Suggest code improvements as pull request comments ready to commit.

    Args:
        pr_url:   Full URL of the pull request.
        extended: If True, use extended mode for more thorough feedback (slower).
    """
    args = [f"--pr_url={pr_url}", "improve"]
    if extended:
        args.append("--extended")
    return await _run_pr_agent(args)


@mcp.tool()
async def ask_question(pr_url: str, question: str) -> str:
    """
    Ask a question about the pull request.

    Args:
        pr_url:   Full URL of the pull request.
        question: The question to ask about the PR.
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "ask", question])


@mcp.tool()
async def reflect(pr_url: str) -> str:
    """
    Ask the PR author questions about the pull request.

    Args:
        pr_url: Full URL of the pull request.
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "reflect"])


@mcp.tool()
async def update_changelog(pr_url: str) -> str:
    """
    Update the changelog based on the PR's contents.

    Args:
        pr_url: Full URL of the pull request.
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "update_changelog"])


@mcp.tool()
async def generate_labels(pr_url: str) -> str:
    """
    Generate labels for the pull request based on its contents.

    Args:
        pr_url: Full URL of the pull request.
    """
    return await _run_pr_agent([f"--pr_url={pr_url}", "generate_labels"])


# ---------------------------------------------------------------------------
# Webhook: auto-trigger on PR events
# ---------------------------------------------------------------------------

def _verify_signature(body: bytes, signature: str, secret: str) -> bool:
    """Verify Gitea webhook HMAC-SHA256 signature."""
    expected = hmac.new(
        secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


async def _auto_review_pr(pr_url: str) -> None:
    """
    Background task: run review, describe, and improve on a PR sequentially.
    Results are logged and pr-agent posts comments to the PR automatically.
    """
    logger.info("[WEBHOOK] Starting auto-review for PR: %s", pr_url)
    for action in AUTO_ACTIONS:
        logger.info("[WEBHOOK] Running action '%s' on %s", action, pr_url)
        try:
            output = await _run_pr_agent([f"--pr_url={pr_url}", action])
            logger.info(
                "[WEBHOOK] Action '%s' completed for %s. Output length: %d chars",
                action, pr_url, len(output),
            )
            logger.info("[WEBHOOK] Action '%s' output:\n%s", action, output[:5000])
        except Exception:
            logger.exception("[WEBHOOK] Action '%s' failed for %s", action, pr_url)
    logger.info("[WEBHOOK] All auto-actions completed for PR: %s", pr_url)


@mcp.custom_route("/webhook", methods=["POST"])
async def handle_webhook(request: Request) -> Response:
    """
    Gitea webhook endpoint. Accepts pull_request events and triggers
    automatic review/describe/improve in the background.
    """
    body = await request.body()

    # Signature verification (if secret is configured)
    if WEBHOOK_SECRET:
        signature = request.headers.get("X-Gitea-Signature", "")
        if not signature or not _verify_signature(body, signature, WEBHOOK_SECRET):
            logger.warning("[WEBHOOK] Invalid or missing signature")
            return JSONResponse({"error": "Invalid signature"}, status_code=403)

    # Parse event type
    event_type = request.headers.get("X-Gitea-Event", "")
    if event_type != "pull_request":
        logger.info("[WEBHOOK] Ignoring event type: %s", event_type)
        return JSONResponse({"status": "ignored", "reason": f"event '{event_type}' not handled"})

    # Parse payload
    try:
        payload = await request.json()
    except Exception:
        logger.error("[WEBHOOK] Failed to parse JSON payload")
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    action = payload.get("action", "")
    # Gitea uses "synchronized" (with d) when source branch is re-pushed;
    # "synchronize" is kept for GitHub-style payloads / older versions.
    if action not in ["opened", "synchronize", "synchronized"]:
        logger.info("[WEBHOOK] Ignoring pull_request action: %s", action)
        return JSONResponse({"status": "ignored", "reason": f"action '{action}' not handled"})

    # Extract PR URL
    pr_url = payload.get("pull_request", {}).get("html_url", "")
    if not pr_url:
        logger.error("[WEBHOOK] No pull_request.html_url in payload")
        return JSONResponse({"error": "Missing PR URL"}, status_code=400)

    pr_title = payload.get("pull_request", {}).get("title", "(unknown)")
    repo_name = payload.get("repository", {}).get("full_name", "(unknown)")
    logger.info(
        "[WEBHOOK] PR opened: %s in %s — %s",
        pr_url, repo_name, pr_title,
    )

    # Launch background task (non-blocking)
    asyncio.create_task(_auto_review_pr(pr_url))

    return JSONResponse({
        "status": "accepted",
        "pr_url": pr_url,
        "actions": AUTO_ACTIONS,
    })


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------
def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments for transport selection."""
    parser = argparse.ArgumentParser(description="PR-Agent MCP Server")
    parser.add_argument(
        "--transport",
        choices=["sse", "streamable-http", "both"],
        default="both",
        help="Transport protocol: sse, streamable-http, or both (default: both)",
    )
    return parser.parse_args()


def _run_combined(mcp_instance: FastMCP) -> None:
    """
    Run both SSE and StreamableHTTP transports simultaneously on the same port
    by merging routes from both Starlette apps into a single combined app.
    """
    import anyio
    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import Mount, Route

    async def _serve() -> None:
        # Build both sub-apps
        sse_app = mcp_instance.sse_app()
        http_app = mcp_instance.streamable_http_app()

        # Collect routes from both apps (skip custom routes — they are
        # already included in each sub-app and would cause duplicates)
        combined_routes: list[Route | Mount] = []
        combined_routes.extend(sse_app.routes)
        # streamable_http_app routes include custom routes again;
        # only pick the streamable-http endpoint route
        for route in http_app.routes:
            if isinstance(route, Route) and route.path == mcp_instance.settings.streamable_http_path:
                combined_routes.append(route)
                break

        combined_app = Starlette(
            debug=mcp_instance.settings.debug,
            routes=combined_routes,
            lifespan=lambda app: mcp_instance.session_manager.run(),
        )

        config = uvicorn.Config(
            combined_app,
            host=mcp_instance.settings.host,
            port=mcp_instance.settings.port,
            log_level=mcp_instance.settings.log_level.lower(),
        )
        server = uvicorn.Server(config)
        await server.serve()

    anyio.run(_serve)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    args = _parse_args()
    transport = args.transport

    logger.info("Starting PR-Agent MCP Server on %s:%d", HOST, PORT)
    logger.info("Transport:       %s", transport)
    if transport in ("sse", "both"):
        logger.info("SSE endpoint:          http://%s:%d/sse", HOST, PORT)
    if transport in ("streamable-http", "both"):
        logger.info("StreamableHTTP endpoint: http://%s:%d/mcp", HOST, PORT)
    logger.info("Webhook endpoint: http://%s:%d/webhook", HOST, PORT)
    logger.info("Auto actions:    %s", ", ".join(AUTO_ACTIONS))
    logger.info("pr-agent path:   %s", PR_AGENT_EXE)

    if transport == "sse":
        mcp.run("sse")
    elif transport == "streamable-http":
        mcp.run("streamable-http")
    else:
        _run_combined(mcp)
