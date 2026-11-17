# syntax=docker/dockerfile:1

FROM node:22-alpine AS frontend_builder

WORKDIR /app

COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build


FROM nginxinc/nginx-unprivileged:1.27-alpine

USER root
RUN apk upgrade --no-cache \
    && rm -rf /usr/share/nginx/html/*
USER 101:101

COPY --from=frontend_builder --chown=101:101 /app/dist /usr/share/nginx/html
COPY --chown=101:101 infra/nginx/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 8080 8443
