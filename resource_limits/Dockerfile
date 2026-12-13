FROM node:24-alpine3.23
WORKDIR /app
COPY engine.mjs policies.mjs server.mjs swap-activity.mjs app-memory.mjs ./
COPY web ./web
CMD ["node", "server.mjs"]
