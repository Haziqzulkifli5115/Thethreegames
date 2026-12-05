# The Nuxt 4 page: built once, then served by Node as a non-root user on port 3100.
FROM node:24-alpine AS build
WORKDIR /web
COPY web/ ./
RUN npm ci && npm run build

FROM node:24-alpine
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3100
WORKDIR /web
COPY --from=build --chown=node:node /web/.output ./.output
USER node
EXPOSE 3100
CMD ["node", ".output/server/index.mjs"]
