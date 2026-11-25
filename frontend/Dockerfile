# syntax=docker/dockerfile:1.7
# CodeSentinel web UI: static build served by unprivileged nginx.
ARG NODE_IMAGE=node:26-alpine@sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5
ARG NGINX_IMAGE=nginx/nginx-unprivileged:stable-alpine-slim@sha256:04c98c78c1de60ddeada00d7d2207dcd146ecd07b61b9941c9a5799cfb258d28

FROM ${NODE_IMAGE} AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY . .
RUN npm run build

FROM ${NGINX_IMAGE} AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY nginx-start.sh /opt/nginx-start.sh
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
ENTRYPOINT ["/bin/sh", "/opt/nginx-start.sh"]
