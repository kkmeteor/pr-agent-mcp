"""
PR-Agent MCP SSE Server
Exposes pr-agent CLI commands as MCP tools via SSE transport.
Run with: python server.py
"""

import asyncio
import logging
import sys

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PR_AGENT_EXE = r"C:\Users\tengfei.ma\pr_agent_env\Scripts\pr-agent.exe"
SUBPROCESS_TIMEOUT = 300  # seconds

HOST = "0.0.0.0"
PORT = 9000

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pr-agent-mcp")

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
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logger.info("Starting PR-Agent MCP SSE Server on %s:%d", HOST, PORT)
    logger.info("SSE endpoint:  http://%s:%d/sse", HOST, PORT)
    logger.info("pr-agent path: %s", PR_AGENT_EXE)
    mcp.run("sse")
