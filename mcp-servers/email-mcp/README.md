# Email MCP server (Cloud Run)

Custom MCP server exposing one tool, `send_email`, backed by the Gmail API with a
**send-only** OAuth scope (`gmail.send`). It cannot read, list, or delete mail.

## Auth setup (one-time, do this locally, not on Cloud Run)
1. In Google Cloud Console, enable the Gmail API on your project.
2. Create an OAuth 2.0 Client ID (type: Desktop app) — gives you `GMAIL_CLIENT_ID` /
   `GMAIL_CLIENT_SECRET`.
3. Run a local OAuth consent flow, requesting **only** the
   `https://www.googleapis.com/auth/gmail.send` scope, to obtain a refresh token
   for the sending account. (google-auth-oauthlib's `InstalledAppFlow` is the
   standard way to do this — run it once on your laptop, copy the resulting
   refresh token.)
4. Store `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` in GCP
   Secret Manager and wire them into the Cloud Run service as env vars.

## Build & test locally
```
docker build -t email-mcp .
docker run -p 8080:8080 \
  -e GMAIL_CLIENT_ID=$GMAIL_CLIENT_ID \
  -e GMAIL_CLIENT_SECRET=$GMAIL_CLIENT_SECRET \
  -e GMAIL_REFRESH_TOKEN=$GMAIL_REFRESH_TOKEN \
  email-mcp
```
