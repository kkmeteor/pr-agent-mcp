"""
pr-agent CLI wrapper
Loads ~/.secrets.toml into environment variables before invoking pr-agent.exe,
replicating the same injection logic used by the MCP server.

Usage:
    python pr_agent_cli.py --pr_url=http://... review
    python pr_agent_cli.py --pr_url=http://... describe
    python pr_agent_cli.py --pr_url=http://... improve
"""
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

PR_AGENT_EXE = os.environ.get(
    "PR_AGENT_EXE",
    r"C:\Users\tengfei.ma\pr_agent_env\Scripts\pr-agent.exe",
)
SECRETS_PATH = Path.home() / ".secrets.toml"


def build_env() -> dict[str, str]:
    """Read ~/.secrets.toml and inject as SECTION__KEY env vars for dynaconf."""
    env = os.environ.copy()
    if not SECRETS_PATH.exists():
        print(f"[WARN] Secrets file not found: {SECRETS_PATH}", file=sys.stderr)
        return env

    with open(SECRETS_PATH, "rb") as f:
        data = tomllib.load(f)

    count = 0
    for section, values in data.items():
        if not isinstance(values, dict):
            continue
        for key, value in values.items():
            env_key = f"{section.upper()}__{key.upper()}"
            if env_key in os.environ:
                continue
            if isinstance(value, (list, dict)):
                env[env_key] = json.dumps(value)
            elif isinstance(value, bool):
                env[env_key] = str(value).lower()
            else:
                env[env_key] = str(value)
            count += 1

    print(f"[INFO] Injected {count} config entries from {SECRETS_PATH}", file=sys.stderr)
    return env


if __name__ == "__main__":
    if not sys.argv[1:]:
        print("Usage: python pr_agent_cli.py <pr-agent args...>", file=sys.stderr)
        sys.exit(1)

    env = build_env()
    cmd = [PR_AGENT_EXE] + sys.argv[1:]

    try:
        result = subprocess.run(cmd, env=env)
        sys.exit(result.returncode)
    except FileNotFoundError:
        print(f"[ERROR] pr-agent.exe not found: {PR_AGENT_EXE}", file=sys.stderr)
        sys.exit(1)
