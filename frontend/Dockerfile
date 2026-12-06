FROM node:22.23.5-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS build
WORKDIR /workspace/frontend
ENV CI=1
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG EXPO_PUBLIC_API_URL
ARG EXPO_PUBLIC_WS_URL
ARG EXPO_PUBLIC_BASE_PATH
ARG EXPO_PUBLIC_LOCAL_HTTP=0
ARG EXPO_PUBLIC_PAGES_LOOPBACK=0
ENV EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL \
    EXPO_PUBLIC_WS_URL=$EXPO_PUBLIC_WS_URL \
    EXPO_PUBLIC_BASE_PATH=$EXPO_PUBLIC_BASE_PATH \
    EXPO_PUBLIC_LOCAL_HTTP=$EXPO_PUBLIC_LOCAL_HTTP \
    EXPO_PUBLIC_PAGES_LOOPBACK=$EXPO_PUBLIC_PAGES_LOOPBACK
RUN npm run build:web \
    && mkdir -p "/webroot${EXPO_PUBLIC_BASE_PATH}" \
    && cp -a dist/. "/webroot${EXPO_PUBLIC_BASE_PATH}/"

FROM nginx:1.30.1-alpine@sha256:c819f83c54b0361f5557601bf5eb4943d09360e7a7fdf426afc466570f45874d
COPY frontend/nginx.conf /etc/nginx/nginx.conf
COPY --from=build /webroot /webroot
EXPOSE 8080
USER nginx
ENTRYPOINT []
CMD ["nginx", "-g", "daemon off;"]
