# ─────────────────────────────────────────────────────────────────
#  CodeSentinel Frontend Dockerfile
#  Stage 1: build React/Vite bundle
#  Stage 2: serve with Nginx
# ─────────────────────────────────────────────────────────────────
FROM node:20-alpine AS builder

WORKDIR /app

ENV NODE_ENV=production

# Install deps first (better layer caching)
COPY frontend/package*.json ./
RUN npm ci --only=production=false

# Copy source and build
COPY frontend/ .
RUN npm run build

# ─────────────────────────────────────────────────────────────────
FROM nginx:1.25-alpine AS runner

LABEL org.opencontainers.image.title="CodeSentinel Frontend"
LABEL org.opencontainers.image.version="1.0.0"

# Remove default nginx site
RUN rm -rf /usr/share/nginx/html/*

# Copy built assets
COPY --from=builder /app/dist /usr/share/nginx/html

# Custom nginx config (SPA routing + API proxy)
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://localhost:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
