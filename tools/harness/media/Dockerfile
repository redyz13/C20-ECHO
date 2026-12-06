ARG BROWSER_IMAGE=mcr.microsoft.com/playwright:v1.64.1-noble@sha256:2f05f8a734509a7b3f26a912639488ee08f58a7b292d14d62271bcff9038768f
FROM ${BROWSER_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends pulseaudio=1:16.1+dfsg1-2ubuntu10.1 && rm -rf /var/lib/apt/lists/*
WORKDIR /lab
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY runner.mjs audio-start.sh pulse.pa ./
RUN chmod 0555 /lab/audio-start.sh
USER pwuser
ENTRYPOINT ["/lab/audio-start.sh", "node", "/lab/runner.mjs"]
