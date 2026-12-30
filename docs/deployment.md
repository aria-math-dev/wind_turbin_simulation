# Educational demo deployment

## Choose a profile

Use `backend.main:app` only on a trusted workstation. Its SQLite history and custom material features have no user isolation. Do not expose that service through a public proxy. Use `backend.demo:app` for the stateless profile. Only the gateway binds a host port in Compose.

## Stage and verify

Run these commands at the repository root with Docker Compose v2.

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
curl --fail http://127.0.0.1:8080/api/health
curl --fail http://127.0.0.1:8080/api/v1/meta
curl --fail -H 'Content-Type: application/json' -d '{"building":{},"wind":{"angle_deg":30},"surge":{"depth_m":2,"angle_deg":90}}' http://127.0.0.1:8080/api/simulate
```

Confirm `history_enabled` is false and the angles are 30° and 90°. A request to `/api/v1/simulations` must return 404. Run the [browser checks](../frontend/README.md) with `DEMO=1`. Check that the report downloads, the comparison loads and history stays hidden. Stop the preview with `docker compose down`.

## Frontend proxy

When serving Next.js separately, set `SIMULATION_API_URL` on the server at runtime. Point public instances only at the restricted demo service behind a rate-limiting gateway. The default is the loopback development API on port 8000. The runtime proxy accepts known GET, POST and DELETE routes, caps incoming JSON and rejects redirects. Supply a deployment protection credential only as a server-side secret for a trusted HTTPS upstream. Never use a browser-visible variable for it. Compose sends API traffic directly through NGINX to the demo service.

## Operational limits

- Bind an HTTPS edge to the loopback gateway. Keep API port 8000 and web port 3000 private. When another proxy sits in front, configure the trusted client IP chain or enforce visitor limits at that edge. Otherwise the gateway may see one shared upstream address.
- The gateway applies [NGINX request limits](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html) at three requests per second per observed address with a burst of twelve. The [body cap](https://nginx.org/en/docs/http/ngx_http_core_module.html#client_max_body_size) is 2,000,000 bytes. WebGL uploads must also satisfy the [API limits](api_contract.md).
- Each demo instance admits two solver jobs. A cancellable process runs each job with a 15 s deadline. Proxy read timeout is 18 s. Browser calls time out at 20 s. The API container has two CPUs and 1,536 MiB available. Capacity is per replica.
- Monitor health, response latency, memory, restarts and HTTP 413, 429, 503 and 504 counts. Avoid recording bodies or uploaded geometry. Investigate solver warnings separately from infrastructure failures. Inspect `docker compose logs --tail=100` during an incident.

## Release and rollback

CI builds both images, checks Compose startup, runs the numerical suite and runs Playwright against both profiles. Publishing is opt-in. Configure required reviewers for the **educational-release** GitHub environment before using the manual workflow. Require successful integration and backend checks in branch protection. These repository settings must be verified separately.

After independent approval, run **Educational demo** on the reviewed main commit with publishing enabled. The workflow retests and tags its exact images in GitHub Container Registry with the commit ID. It does not route traffic. Record the two image digests and gateway configuration together. Pin reviewed base image digests and dependency versions for a reproducible production rebuild. Establish the target host, TLS, retention policy and monitoring before cutover.

Stage the approved pair on an isolated host, run the checks above, then transfer traffic. For rollback, return traffic to the previous healthy instance and restore its paired image digests and gateway configuration. Repeat health, simulation and negative history probes. The demo has no persistent user data to migrate. Never replace a private SQLite database during rollback.
