# The sandbox image: what an agent's shell has (Python with pytest, numpy and pandas, git, ripgrep), OpenCode at a
# pinned release, and the pinned public repositories of the repo tasks. The build context is this folder's parent, bench/agentic-lane.
FROM python:3.12-slim-bookworm
ARG OPENCODE_VERSION=2.2.7
ARG OPENCODE_SHA256=c1682057f0815cb2abdd6e00305f1146ebaf1c167f0335cdb74ddc80008120e7
RUN apt-get update && apt-get install -y --no-install-recommends git ripgrep curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL -o /tmp/opencode.tar.gz \
        https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/opencode-linux-arm64.tar.gz \
    && echo "${OPENCODE_SHA256}  /tmp/opencode.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/opencode.tar.gz -C /usr/local/bin opencode && rm /tmp/opencode.tar.gz
RUN pip install --no-cache-dir pytest==8.3.4 numpy==2.1.3 pandas==2.2.3
COPY tasks/repos.json image/clone.py image/forward.py image/agent.sh /opt/al/
RUN python3 /opt/al/clone.py /opt/al/repos.json /opt/repos && chmod 0755 /opt/al/agent.sh
WORKDIR /work
