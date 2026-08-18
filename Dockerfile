# ---- Build stage: install dependencies ----
FROM python:3.12-slim AS builder

WORKDIR /app

RUN python -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"

# Install pr-agent (Linux binary) and MCP server dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple pr-agent && \
    pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# ---- Runtime stage ----
FROM python:3.12-slim

# git is needed by pr-agent for some operations
# Use Aliyun mirror for faster apt downloads in China
RUN sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get update && \
    apt-get install -y --no-install-recommends git && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder /app/venv /app/venv
ENV PATH="/app/venv/bin:$PATH"

# pr-agent binary path inside the container
ENV PR_AGENT_EXE="/app/venv/bin/pr-agent"

# Copy application code
COPY server.py .

EXPOSE 9000

# Default: run with both transports
CMD ["python", "server.py", "--transport", "both"]
