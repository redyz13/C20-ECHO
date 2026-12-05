# Local demonstration via GitHub Pages

This opt-in configuration is for synthetic demonstration data on the same
machine as the browser. GitHub Pages serves static files; the browser talks
directly to the loopback-bound backend. It is not a public backend deployment.

## Build and deployment settings

In the relevant GitHub repository, explicitly set the repository variable
`ECHO_PAGES_LOCAL_BACKEND=1` to enable this demo mode. CI and isolated replay
then default to `http://localhost:8080` and `ws://localhost:8080/ws/signaling`.
`ECHO_PAGES_ENABLED=true` enables Pages deployment. For a different local port,
set both `ECHO_PUBLIC_API_URL` and `ECHO_PUBLIC_WS_URL` explicitly and use the
same `ECHO_BACKEND_PORT` when starting the server. Do not mix local and public
endpoints. Configure the flag before the reviewed merge so the normal main
push CI can publish the intended build. The previous workflow ignores this
new flag.

The API and signaling endpoints must use the same explicit localhost port.
Rebuild and redeploy Pages after changing these build-time values. The same
configuration is passed to isolated CI replay. Without the explicit opt-in,
project-site builds still require HTTPS/WSS (or both endpoints omitted).

## Start the server

From the corresponding repository, with its own Compose project name:

```powershell
$env:COMPOSE_PROJECT_NAME = 'echo-sandbox-local'
python infra/local.py up --server-only --pages-origin https://owner.github.io
```

Replace `owner` with the actual Pages owner. The origin has no project path.
Only backend, postgres and turn are started; an existing local frontend is
stopped. PostgreSQL is not published to the host. Existing volumes are retained.
Use one stack at a time unless backend and TURN port mappings are deliberately
separated. Never point one repository's demo to the other's database.

Pages mode allows the specified HTTPS origin and the two existing local
frontend origins. It requests a project-specific session cookie with Secure,
HttpOnly, SameSite=None and Partitioned attributes. Modern browsers may require
a local-network/loopback permission. Grant it only to the intended demo site.
Cookie behavior and permission support vary by browser; do not disable browser
security or use real identities to work around a rejected request. Pages sites
under the same GitHub owner share an origin, so this is not a production
security boundary. The current authentication design needs its own security
review for any public deployment, including CSRF protection.

## Local development and regression

The existing command still starts the complete local stack, with the original
configuration and no Pages cookie override:

```powershell
python infra/local.py up
```

To start both frontends against the same demo server, omit `--server-only`
from the Pages-mode command. Use `http://localhost:3000/` for the local frontend.
Verify actual session creation and protected-resource access in the browser in
both modes. A successful health check alone does not establish authentication.
Use `python infra/local.py status` and `python infra/local.py down` for normal
status and shutdown. Do not delete the data volume to switch modes.

The WS URL is configuration only until the signaling feature is implemented;
TURN health is not proof of an end-to-end communication session.
