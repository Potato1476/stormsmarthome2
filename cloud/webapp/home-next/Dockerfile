# Giao diện Next.js cho chủ nhà. Build nhiều tầng, chạy bản standalone
# (chỉ server.js + phụ thuộc cần thiết, không có node_modules đầy đủ).
FROM node:22.11.0-alpine3.20 AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22.11.0-alpine3.20 AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# Đích chuyển tiếp /api/* được ghi vào bản build (routes-manifest), nên phải có lúc build.
ARG API_ORIGIN=http://iot-data-api:9000
ENV API_ORIGIN=$API_ORIGIN
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22.11.0-alpine3.20 AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public
USER app
EXPOSE 3000
CMD ["node", "server.js"]
