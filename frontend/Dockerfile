# syntax=docker/dockerfile:1.7
# CodeSentinel web UI: static build served by unprivileged nginx.
ARG NODE_IMAGE=node:26-alpine@sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:stable-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03

FROM ${NODE_IMAGE} AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY . .
RUN npm run build

FROM ${NGINX_IMAGE} AS runtime
USER root
# Apply the fixed Alpine packages while the upstream base image catches up.
RUN apk del nginx-module-geoip nginx-module-image-filter nginx-module-njs nginx-module-xslt
RUN apk add --no-cache brotli-libs=1.2.1-r0 curl=8.23.0-r0 libcurl=8.23.0-r0 libexpat=2.10.0-r0 libxml2=2.13.9-r3 libxslt=1.1.43-r4 musl=1.2.6-r3 musl-utils=1.2.6-r3 nginx=1.30.7-r0 zlib=1.4-r0
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY nginx-start.sh /opt/nginx-start.sh
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
ENTRYPOINT ["/bin/sh", "/opt/nginx-start.sh"]
