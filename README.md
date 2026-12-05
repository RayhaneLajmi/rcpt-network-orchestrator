# RCPT — Network Orchestrator

**Provision and audit multi-vendor routers straight from service tickets, safely.**

RCPT drives **Cisco IOS, Juniper Junos, Arista EOS, MikroTik RouterOS and FRR** over SSH. It previews and diffs every
configuration before it touches a device, backs up the running config, verifies the result and rolls back automatically on failure.

## Why I built it

During a network internship I saw how slow and error-prone manual router provisioning is: copying parameters from a ticket,
editing configs by hand, pushing them and hoping nothing breaks. I designed and built RCPT from scratch, on my own, to make
that workflow fast, repeatable and safe. All development and testing was done against virtual lab devices and fictitious customers.

## Features

- **Ticket-driven provisioning**: customer and service parameters become device configurations through Jinja2 templates
- **Multi-vendor**: Cisco IOS, Juniper Junos, Arista EOS, MikroTik RouterOS and FRR over SSH (Paramiko), plus serial console
- **Safe deployments**: config preview and diff, automatic pre-deploy backup, post-deploy verification, automatic rollback, per-device locking
- **Security**: role-based access (viewer / operator / admin), scrypt password hashing, JWT sessions in HttpOnly cookies, account lockout,
  CSRF protection, device credentials encrypted at rest (Fernet), SSH host-key verification, full audit log
- **Runs anywhere**: web app, desktop app, or a single Windows `.exe`; team deployment with Docker + Cloudflare Tunnel
- **Tested**: 85 automated tests (pytest)

## Tech stack

Python · FastAPI · SQLAlchemy · Paramiko · Jinja2 · React · TypeScript · Vite · Docker · Cloudflare Tunnel · pytest

## Quick start

```bash
pip install -e ".[desktop]"      # desktop window (omit [desktop] to use your browser instead)
rcpt                              # desktop app  (Windows: double-click Launch_RCPT.bat)
rcpt-server --port 8470           # web server    (Windows: Start_RCPT.bat)
```

On first start the UI asks you to create the administrator account. There are no default credentials.

### Windows app (RCPT.exe)
`build_exe.bat` produces a single **`dist\RCPT.exe`** (~27 MB) that needs no Python install: double-click it and RCPT opens in
its own window (Microsoft Edge WebView2, built into Windows 10/11). Hand that one file to anyone who should run RCPT on their PC.
- Its data (`rcpt.db`, `config.json`, vault key, SSH `known_hosts`, backups, `desktop.log`) lives in `%USERPROFILE%\.rcpt`
  (or `RCPT_HOME`), not next to the .exe, so it can run from Downloads, a USB stick or Program Files.
- Each PC running the .exe has its **own** data and reaches the routers *that* PC can reach. To share one set of data with a
  team, run one server (below) and have everyone use the browser instead.
- Windows SmartScreen may warn about an unsigned app the first time: *More info → Run anyway* (code signing removes this).

### Serving a team
Recommended: Docker + Cloudflare Tunnel + Cloudflare Access — see [`deploy/cloudflare/README.md`](deploy/cloudflare/README.md).

Manual alternative: `rcpt-server --host 0.0.0.0` listens on the network. **Put it behind HTTPS** (Caddy, nginx, IIS…) and set
`RCPT_COOKIE_SECURE=1`. If the server is reachable before you finish setup, set `RCPT_SETUP_TOKEN=<random>` so only
someone holding the token can create the first admin.

## Roles

| Role | Can do |
|---|---|
| viewer | Read devices, customers, inventory, tickets, audit log, settings |
| operator | + create/edit records, discover/ping devices, view backups, preview and deploy template-based configs |
| admin | + delete records, deploy raw CLI, manage users, view security events, change settings |

## Security notes
- Passwords: scrypt. Sessions: signed JWT in an `HttpOnly`, `SameSite=Strict` cookie; changing a password, changing a role or disabling a user
  revokes that user's existing sessions. 5 failed sign-ins lock the account for 15 minutes. All auth events are recorded.
- State-changing requests must carry `X-RCPT-CSRF: 1` (the UI does this); there is no CORS.
- Device SSH passwords are encrypted at rest (Fernet) and never returned by the API. The key lives in `RCPT_VAULT_KEY` or `~/.rcpt/vault.key` — **back it up**; without it stored passwords cannot be decrypted.
- Free-text fields that reach CLI templates reject newlines and shell-ish characters. Every deployment records *who* ran it.
- Deployments to the same device are serialised; a pre-deploy snapshot is saved; failed deployments roll back.

## Configuration (environment)
| Variable | Purpose | Default |
|---|---|---|
| `RCPT_DB_URL` | SQLAlchemy URL | `sqlite:///./rcpt_app.db` |
| `RCPT_JWT_SECRET` | Session signing secret | generated in `~/.rcpt/jwt.secret` |
| `RCPT_VAULT_KEY` | Fernet key for device passwords | `~/.rcpt/vault.key` |
| `RCPT_SESSION_HOURS` | Session lifetime | `8` |
| `RCPT_COOKIE_SECURE` | Force the `Secure` cookie flag | auto on HTTPS |
| `RCPT_SETUP_TOKEN` | Required to create the first admin | unset |
| `RCPT_HOME` | Folder for `vault.key`, `jwt.secret`, SSH `known_hosts` and config backups | `~/.rcpt` |
| `RCPT_TRUST_FIRST_SSH` | `1` = trust a router's SSH host key the first time RCPT connects (TOFU). Otherwise unknown keys are refused until added to `RCPT_HOME/known_hosts` (e.g. `ssh-keyscan <ip> >> known_hosts`) | unset (strict) |

## Development
```bash
pip install -e ".[dev]" && pytest
cd frontend && npm install && npm run dev      # http://localhost:5173, proxies /api to :8470
npm run build                                  # writes src/rcpt/web/static (committed so pip installs work)
```
The original PySide6 desktop UI is still available as `rcpt-qt` (`pip install -e ".[qt]"`); it has no sign-in and shares the same database.

## Author

Built by **Rayhane Lajmi**: [LinkedIn](https://www.linkedin.com/in/rayhane-lajmi-a07a22415) · [GitHub](https://github.com/RayhaneLajmi)

## License

Copyright © 2026 Rayhane Lajmi. All rights reserved. The source is published for viewing and evaluation;
please contact me before reusing any part of it.
