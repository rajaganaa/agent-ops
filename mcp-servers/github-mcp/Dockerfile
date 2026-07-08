# Wraps the official GitHub MCP server (stdio transport) with an HTTP/SSE gateway so it can
# run on Cloud Run, which requires services to speak HTTP. supergateway bridges stdio <-> SSE.
FROM node:20-slim

RUN npm install -g @modelcontextprotocol/server-github supergateway

# Read-only, single-repo-scoped fine-grained PAT, injected at deploy time via
# Cloud Run env var / Secret Manager. Never bake the token into the image.
ENV GITHUB_PERSONAL_ACCESS_TOKEN=""
ENV PORT=8080

EXPOSE 8080

CMD ["sh", "-c", "npx -y supergateway --stdio 'npx -y @modelcontextprotocol/server-github' --port ${PORT} --baseUrl http://0.0.0.0:${PORT} --ssePath /sse --messagePath /message"]
