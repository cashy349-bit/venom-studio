# VENOM AI PRO V8 Nexus — full source upgrade

This archive upgrades V7.1 Atelier in place. It contains no live .env, database,
API keys, logs, tunnel credentials or user files. Additive SQLite migrations retain
V7.1 wallets, daily credits, chats, workspaces and settings. Test a copy privately
before enabling customer sales. Keep the pre-upgrade backup.

## Termux installation
Stop the old bot and tunnel in their existing sessions (Ctrl+C). Check the exact
processes with:
    pgrep -af 'bot\.py|venom_runtime\.py|ssh.*localhost\.run'
If a process remains, identify its PID and use kill -TERM PID. Never remove the
database or lock file to force a second instance. Detach tmux with Ctrl+B, D.

    pkg install python unzip tmux openssh curl -y
    cd ~
    cp -a venom_ai_v6 "venom_backup_$(date +%s)"
    cd ~/venom_ai_v6
    unzip -o /storage/emulated/0/Download/venom_v83_liquid_full.zip
    pip install -r requirements.txt
    python -m unittest discover -q

Edit .env without replacing its credentials or DATABASE. Set or add each key only
once:
    BOT_NAME=VENOM AI PRO V8 Nexus
    NEXUS_CATALOG=1
    ALLOW_PAID=1
    VENICE_ONLY=0
    MINI_APP_ENABLED=1
    MINI_APP_PORT=8765
    VENOM_TUNNEL_MODE=managed

ALLOW_PAID=1 enables actual paid upstream calls. It is not free to the operator.
The model picker now presents services as credit access (original model IDs can
still contain :free). The user pays a service charge plus a conservative estimated
cost surcharge. Never present a zero-priced upstream service as actually paid.
A model can still be unavailable, over context, blocked by the operator or above
the request cap. Unsupported modalities, unknown/additional fee structures and
dynamic router aliases are excluded. Vision currently requires zero-priced image
input to avoid unreserved fees. Venice is an optional model, not a refusal guarantee.

Recommended starting caps for private testing:
    DAILY_API_BUDGET_USD=0.50
    MAX_REQUEST_USD=0.05

The owner can update future reservations with /budget DAILY_USD REQUEST_USD CONFIRM
(the UI also exposes this). The confirmed override is saved in the DB. Provider
billing and search charges are estimates; also configure provider-side spending
limits. Owner has unlimited internal credits but still shares the upstream
budget. Owner has reserved capacity, but one mutable task per user is admitted at
a time, to protect workspace and checkpoints.

## Run both sessions
Terminal 2 (bot and local Mini App backend):
    cd ~/venom_ai_v6
    termux-wake-lock
    tmux new -s venom-bot 'python -u venom_runtime.py bot 2>&1 | tee -a venom.log'

Terminal 1 (tunnel supervisor, start after backend):
    cd ~/venom_ai_v6
    termux-wake-lock
    tmux new -s venom-live 'python -u venom_runtime.py tunnel 2>&1 | tee -a tunnel.log'

If a named session exists, attach instead of starting a second runner. If the SSH
host key is unknown or changed, verify it against the provider through a trusted
channel first; do not bypass host-key verification. Use /miniapp or the refreshed
Telegram menu, not an old message. The rotating tunnel is for testing only;
its provider can throttle, rotate or terminate the tunnel even with a supervisor.

    python venom_runtime.py status
    tail -n 20 venom.log
    tail -n 20 tunnel.log

For Telegram DNS or TLS failures:
    python -c 'import socket; print(socket.getaddrinfo("api.telegram.org",443)[0][4])'
    curl -sS --max-time 20 -o /dev/null -w 'Telegram HTTP: %{http_code}\n' https://api.telegram.org/

An HTTP response confirms connectivity for that request only. Android battery
optimization, sleep, network loss and private DNS can interrupt phone hosting.
Allow Termux unrestricted battery use when available. No code can restore an
offline device or guarantee tunnel uptime.

## Stable hosting (optional)
For a real customer service, move the code and a consistent SQLite backup to a
trusted VPS, preserve .env privately and use a dedicated unprivileged account.
Configure an owned domain pointing to the VPS, HTTPS (e.g. Caddy), firewall, and
a service supervisor. Expose only the reverse proxy; the Mini App stays on
127.0.0.1:8765. Configure:
    VENOM_TUNNEL_MODE=static
    MINI_APP_URL=https://your-real-domain.example
Run only:
    python -u venom_runtime.py bot
Example Caddyfile (replace the placeholder):
    your-real-domain.example {
        reverse_proxy 127.0.0.1:8765
    }
Configure a systemd service with WorkingDirectory, User, ExecStart using the
absolute Python path, Restart=on-failure and private filesystem permissions.
No domain, VPS or external hosting account is provisioned in this ZIP.

## Model selection and professional tools
/models or Mini App model picker: live catalog, task hints, search, estimate.
/use EXACT_MODEL_ID: pin a compatible model; /auto for task-based selection.
/modelinfo EXACT_MODEL_ID: model capability and estimated credit charge.
Hints are inferred from catalog metadata and names, not tested model rankings.
Different task modes may select different models automatically.
/agent topic: planner, developer, reviewer, tester stages.
/agentmodel planner MODEL_ID (also developer, reviewer, tester; or auto).
Each stage reserves credits; /continue resumes a saved stage after interruption
or insufficient credits. This is sequential multi-model orchestration, not
parallel autonomous execution. Partial provider streams are not exact resumable
token positions; saved work resumes from completed stages.
/checkpoint label, /checkpoints, /restore ID CONFIRM, /checkpointzip ID,
/deletecheckpoint ID. Source snapshots only, up to ten versions per user and
bounded storage. Binary vault and the separate chat state are not restored.
/debug error description, /check, /testgen, /deps, /schema requirements.
/audit CONFIRM: checks up to 20 exact pinned public dependency versions via OSV.
No safety certification or automatic execution of AI-generated code.
/importgithub OWNER/REPO: import a bounded public repository archive; export via
/zip or file vault. No write access to GitHub, no credential collection.
The editor saves source atomically with a checkpoint, and shows source diffs.
Website preview is intentionally non-executable in the authenticated Mini App.
/remember label | value, /memory, /forget label, /forget ALL: user-directed
long-term preferences. Do not store secrets. Memory off excludes saved memory
and conversation history from requests. Context compression uses bounded
extractive excerpts, so omitted details may need restating.

## Research
Configure a licensed Brave Search API key privately:
    ENABLE_WEB=1
    BRAVE_SEARCH_KEY=...
    RESEARCH_SEARCH_COST_USD=...
The final field is the operator's verified maximum upstream USD cost per search,
not a suggested price. Research reserves two searches plus AI usage.
/research topic or /deepresearch topic: two public search queries, up to ten
snippets and source links, then synthesis. It does not crawl full webpages or
guarantee source correctness. Do not send confidential data in search queries.

## Credits and owner
Existing /daily (67, unused daily allowance expires at midnight IST), /invite
(20 for each side of qualifying referral), Stars purchase packs, promo codes,
marketplace, personal API controls and privacy controls remain. Paid permanent
credits do not expire at midnight. /plans and /pass NAME are optional one-time
30-day membership passes; no recurring subscription. Configure before sale:
    /setplan Pro STARS CREDITS
    /setplan Developer STARS CREDITS
Set actual numeric prices and credit amounts based on costs; no preset profit
guarantee. /streak tracks daily claims, /leaderboard is anonymous.
Enable optional permanent-credit gifts with ENABLE_GIFTS=1, then
/gift USER_ID CREDITS CONFIRM. /dashboard, /modelblock ID on|off (on = blocked),
/budget DAILY_USD REQUEST_USD CONFIRM, /schedule YYYY-MM-DD HH:MM | text,
 /announcements on|off (opt-in scheduled announcements), /maintenance.
Existing /admin, refunds, revenue ledger, pack and promo controls remain.
Daily local backups (three retained) are under private_backups/ unless
AUTO_BACKUP=0. Set OWNER_HEALTH_ALERTS=1 for optional tunnel-status notifications.
Keep backups private, and test restoring separately.

## Optional build and test worker
APK/EXE creation remains limited to the existing supported builder routes and
owner policy. No compiler or Linux VM is bundled. ZIP source delivery is available.
The optional test service nexus_test_worker.py runs reviewed Python unittest
projects only, on a dedicated disposable Linux VM with Docker. Do not use on
Termux, the bot host, or any machine containing private data. Docker alone is
not a complete defense against malicious code. Install Python and Docker on VM,
pre-pull python:3.12-slim, transfer nexus_test_worker.py and store.py, and set a
random NEXUS_TEST_WORKER_KEY (at least 32 characters) in the VM environment.
The worker binds loopback port 8791 by default; use a trusted SSH forward or
authenticated TLS private connection. Do not expose the worker to the public.
Set NEXUS_TEST_WORKER_URL and NEXUS_TEST_WORKER_KEY in bot .env. Launch worker
on VM via python nexus_test_worker.py; owner /sandbox CONFIRM sends bounded Python
files to run tests. No network, limited memory/time/output, nonroot, read-only
volume. Dependencies are not automatically installed. Public users cannot run
arbitrary uploaded code on your host.

## Validation / limitations
76 selected automated Python tests passed in the build workspace, including
mocked catalog, wallet, checkpoint, research, API, runtime and other tests.
Python source compilation and JavaScript syntax checks passed. The full suite,
real Telegram authentication/payments, OpenRouter inference, external search,
OSV, remote build/test worker, and visual Telegram Mini App acceptance require
testing in your deployed environment. No live infrastructure is supplied.
