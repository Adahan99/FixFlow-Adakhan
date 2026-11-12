# Known Limitations & Security/Reliability Risks

In accordance with SEC-09 and DOC-04, the following items document known limitations and trade-offs in the initial release:

## 1. Local File Storage Persistence (SEC-05)
- **Description**: Uploaded evidence files (photos, request attachments) are stored in the local file system under `uploads/` mapped to Docker volume `uploads_data`.
- **Status & Risk**: For large multi-server horizontal scaling setups, a distributed object store (e.g. S3 / MinIO) would be preferred to avoid local volume synchronization between backend worker nodes.
- **Mitigation**: File access is strictly served via authorized backend endpoints (`/api/v1/files/{id}/download`), enforcing organization boundaries.

## 2. In-Memory WebSocket Broadcast vs. Redis PubSub (API-06)
- **Description**: Live notifications currently leverage fast polling / SSE or single-node WebSocket connections.
- **Status & Risk**: If running multiple ASGI worker processes without a centralized Redis message bus, live events emitted in worker A might not immediately trigger WebSocket events in worker B.
- **Mitigation**: Clients fall back to canonical HTTP REST fetches after reconnections or status transitions.

## 3. Rate Limiting Backend Storage (SEC-03)
- **Description**: Initial rate-limiting uses sliding-window IP limits in application memory.
- **Status & Risk**: In an environment behind a reverse proxy without `X-Forwarded-For` verification, client IP tracking requires proper proxy header trust configuration.
- **Mitigation**: Proxy headers are validated and CORS is restricted to explicit development origins.

