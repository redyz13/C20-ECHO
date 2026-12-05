FROM node:22.23.5-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN npm install --global @github/copilot@1.0.115
WORKDIR /task
ENV HOME=/tmp/echo-home XDG_CONFIG_HOME=/tmp/echo-home COPILOT_HOME=/tmp/echo-home/.copilot
ENTRYPOINT ["/bin/sh", "-ec", "mkdir -p \"$COPILOT_HOME/agents\"; cp /task/.copilot/agents/*.agent.md \"$COPILOT_HOME/agents/\"; exec copilot \"$@\"", "echo-copilot"]
