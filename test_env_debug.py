"""
Debug script: run pr-agent with the same env injection as server.py
Usage: python test_env_debug.py
"""
import tomllib
import json
import os
import subprocess
from pathlib import Path

PR_AGENT_EXE = r"C:\Users\tengfei.ma\pr_agent_env\Scripts\pr-agent.exe"
SECRETS_PATH = Path.home() / ".secrets.toml"
PR_URL = "http://10.10.11.52:3000/SinoUnion/code_review_mcp/pulls/11"


def build_env() -> dict[str, str]:
    env = os.environ.copy()
    print(f"Secrets file: {SECRETS_PATH}")
    print(f"Exists: {SECRETS_PATH.exists()}")
    if not SECRETS_PATH.exists():
        print("[WARN] Secrets file not found!")
        return env

    with open(SECRETS_PATH, "rb") as f:
        data = tomllib.load(f)

    injected = []
    for section, values in data.items():
        if not isinstance(values, dict):
            continue
        for key, value in values.items():
            env_key = f"{section.upper()}__{key.upper()}"
            if env_key in os.environ:
                print(f"  [SKIP] {env_key} (already in shell env)")
                continue
            if isinstance(value, (list, dict)):
                env[env_key] = json.dumps(value)
            elif isinstance(value, bool):
                env[env_key] = str(value).lower()
            else:
                env[env_key] = str(value)

            raw = str(value)
            masked = raw[:4] + "***" + raw[-2:] if len(raw) > 8 else "***"
            injected.append(f"  {env_key} = {masked}")

    print(f"\nInjected {len(injected)} env vars:")
    for line in injected:
        print(line)
    return env


if __name__ == "__main__":
    env = build_env()

    print(f"\n{'='*60}")
    print(f"Running pr-agent review on: {PR_URL}")
    print(f"{'='*60}\n")

    try:
        result = subprocess.run(
            [PR_AGENT_EXE, f"--pr_url={PR_URL}", "review"],
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        print(f"[STDOUT]\n{result.stdout[:4000]}")
        if result.stderr:
            print(f"\n[STDERR]\n{result.stderr[:4000]}")
        print(f"\n[Exit code: {result.returncode}]")
    except subprocess.TimeoutExpired:
        print("[ERROR] Timed out after 300s")
    except FileNotFoundError:
        print(f"[ERROR] pr-agent.exe not found: {PR_AGENT_EXE}")
