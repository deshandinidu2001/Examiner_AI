FROM node:22-bookworm AS build

WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_EXAMINER_DEMO=true
ARG NEXT_PUBLIC_VOICE_WS_URL
ENV NEXT_PUBLIC_EXAMINER_DEMO=$NEXT_PUBLIC_EXAMINER_DEMO
ENV NEXT_PUBLIC_VOICE_WS_URL=$NEXT_PUBLIC_VOICE_WS_URL
COPY apps/web/package*.json ./
RUN --mount=type=secret,id=registry_ca \
    if [ -f /run/secrets/registry_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/registry_ca; fi; \
    npm ci --no-audit
COPY apps/web/next.config.ts apps/web/tsconfig.json apps/web/postcss.config.mjs ./
COPY apps/web/app ./app
COPY apps/web/public ./public
COPY apps/web/scripts ./scripts
RUN npm run build

FROM node:22-bookworm AS runtime
WORKDIR /web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=node:node /web/.next/standalone ./
COPY --from=build --chown=node:node /web/.next/static ./.next/static
COPY --from=build --chown=node:node /web/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
