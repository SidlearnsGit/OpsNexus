# Stage 1: Build static React + TypeScript bundle
# Note: Pin base image digests (@sha256:...) before production releases using:
#   docker buildx imagetools inspect node:22-alpine
FROM node:22-alpine AS builder

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts eslint.config.js ./
COPY public ./public
COPY src ./src
RUN npm run build

# Stage 2: Unprivileged Nginx runtime (non-root UID 101, port 8080)
# Refresh digest monthly alongside `apk upgrade --no-cache` security patching.
FROM nginx/nginx-unprivileged:alpine AS runtime

LABEL org.opencontainers.image.title="OpsNexus Frontend" \
      org.opencontainers.image.authors="Sridhar Nadhannagaru" \
      org.opencontainers.image.source="https://github.com/SidlearnsGit/OpsNexus" \
      org.opencontainers.image.licenses="MIT"

ENV BACKEND_HOST=backend:8000 \
    NGINX_ENVSUBST_FILTER=^BACKEND_HOST$

USER 0
RUN apk upgrade --no-cache

COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=builder /app/dist /usr/share/nginx/html

USER 101
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/nginx-health || exit 1
