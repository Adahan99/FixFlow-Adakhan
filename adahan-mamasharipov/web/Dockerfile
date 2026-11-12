FROM oven/bun:1.1-alpine AS base

WORKDIR /app

COPY package.json ./

# Install dependencies with bun
RUN bun install

COPY . .

# Build Next.js application
RUN bun run build

EXPOSE 3000

ENV PORT=3000
ENV NODE_ENV=production

CMD ["bun", "run", "start"]

