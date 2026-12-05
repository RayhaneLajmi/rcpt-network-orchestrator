# Deploying RCPT behind a Cloudflare Tunnel

RCPT must run on a machine that can reach your routers (SSH to their management IPs). The tunnel makes that machine
reachable at `https://rcpt.example.com` **without opening any inbound port** and gives you HTTPS for free.

```
browser ──HTTPS──> Cloudflare (Access login) ──tunnel──> cloudflared ──> rcpt:8470 ──SSH──> routers
```

## 1. Create the tunnel (once, in the Cloudflare dashboard)
1. Zero Trust → Networks → Tunnels → **Create a tunnel** → *Cloudflared*. Name it `rcpt`.
2. Copy the **token** from the install command it shows (the long string after `--token`). Put it in `.env` as `TUNNEL_TOKEN`.
3. **Public hostname** tab → add: subdomain `rcpt`, your domain, Service = **HTTP** `rcpt:8470`.
   (`rcpt` is the compose service name; use `localhost:8470` instead if you run cloudflared natively.)

## 2. Put Cloudflare Access in front (strongly recommended)
Zero Trust → Access → Applications → **Add** → Self-hosted:
- Application domain: `rcpt.example.com`
- Policy: **Allow**, include only your team's emails (or your identity provider group).

Without this, anyone on the internet can reach RCPT's login page. With it, they must first pass Cloudflare's login,
and RCPT's own accounts/roles still apply on top.

## 3. Start it
```bash
cp deploy/cloudflare/.env.example .env      # fill in TUNNEL_TOKEN and RCPT_SETUP_TOKEN
docker compose up -d --build
docker compose logs -f
```
Open `https://rcpt.example.com`, pass Access, enter the **setup token**, and create the admin account.

## Backups and upgrades
- All state is in the `rcpt-data` volume (`/data`): `rcpt.db`, `.rcpt/vault.key`, `.rcpt/jwt.secret`, config snapshots.
  **Back up the whole volume** — without `vault.key` the stored device passwords are unrecoverable.
  `docker run --rm -v rcpt_rcpt-data:/data -v "$PWD":/out alpine tar czf /out/rcpt-backup.tgz -C /data .`
- Upgrade: `git pull && docker compose up -d --build`.

## Limits
- **Serial consoles** need the adapter physically on the Docker host. On Linux pass it with `devices:`; Docker Desktop
  on Windows/macOS cannot pass USB serial through — run `rcpt-server` natively there instead (same tunnel, `localhost:8470`).
- **Subnet discovery** scans from inside the container's network; it sees whatever the Docker host can route to.
- Native (non-Docker) option: install `cloudflared`, run `rcpt-server` with `RCPT_COOKIE_SECURE=1 RCPT_SETUP_TOKEN=…`,
  and point the public hostname at `http://localhost:8470`.
