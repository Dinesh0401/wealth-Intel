# Private synthetic deployment

This deployment is for simulated data only. It does not use Upstox, contain real market data, place trades, or require a paid AI API.

On an owner-controlled Linux host with Docker Engine and Compose v2, from repository root:

```sh
umask 077
mkdir -p "$HOME/.wealthintel-private"
chmod 700 "$HOME/.wealthintel-private"
export SYNTHETIC_SESSION_FILE="$HOME/.wealthintel-private/session"
test -f "$SYNTHETIC_SESSION_FILE" || python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$SYNTHETIC_SESSION_FILE"
chmod 444 "$SYNTHETIC_SESSION_FILE"
docker compose -f deploy/synthetic/compose.yaml up -d --build --wait
curl --fail http://127.0.0.1:8766/health
```

The host directory is private; the file is readable inside the non-root container. Never commit or paste the secret into chat. Use a dedicated secret unrelated to Upstox.

The service binds host port 8766 only to loopback. For owner-only mobile access, configure your private Tailscale network with access controls, then use `tailscale serve --bg 8766` on the host. Never enable Funnel or public port forwarding. Open the resulting private HTTPS hostname in the Android synthetic market dialog with path `/api/synthetic/latest` and the session secret. The Android viewer is a manual snapshot client, not a live stream.

The named volume persists across container recreation on the same host. It retains at most 10,000 timestamp groups after successful cleanup. Back up the volume separately if needed; do not use `docker compose down -v` on a persistent installation. Readiness reflects recent successful synthetic batches, not a real market session. Compose restart policy handles process exit; health status alone does not restart an unhealthy container.

The GitHub smoke workflow runs a bounded synthetic-only deployment in an ephemeral runner and deliberately deletes its test volume. It does not provision a cloud VM, permanent disk, public URL, TLS certificate, or physical Android device. A separately authorized host is required for permanent deployment; no paid resources are configured.
