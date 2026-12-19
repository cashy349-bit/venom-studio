![venom-studio](docs/header.svg)

[![Tests](https://github.com/cashy349-bit/venom-studio/actions/workflows/tests.yml/badge.svg)](https://github.com/cashy349-bit/venom-studio/actions/workflows/tests.yml) [![GitHub stars](https://img.shields.io/github/stars/cashy349-bit/venom-studio?style=flat&color=248663)](https://github.com/cashy349-bit/venom-studio/stargazers) [![Last commit](https://img.shields.io/github/last-commit/cashy349-bit/venom-studio)](https://github.com/cashy349-bit/venom-studio/commits/main/) [![Issues](https://img.shields.io/github/issues/cashy349-bit/venom-studio)](https://github.com/cashy349-bit/venom-studio/issues)

Turn a Telegram conversation into a project you can download. Choose a model, ask for a change, then keep a checkpoint before editing the next version.

[Quick start](#quick-start) · [Try a project](#try-a-project) · [Inside the bot](#inside-the-bot) · [Operator notes](NEXUS_SETUP.md)

## Quick start

Use Python 3.12 or 3.13. On Android, install Git and Python in Termux first. Get a bot token from [BotFather](https://t.me/BotFather) and a key from [OpenRouter](https://openrouter.ai/keys).

```sh
git clone https://github.com/cashy349-bit/venom-studio.git
cd venom-studio
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
umask 077
touch .env
nano .env
```

Fill in `BOT_TOKEN`, `OPENROUTER_API_KEY` and your numeric Telegram `OWNER_ID`. Keep the bot private during testing. The starter configuration disables paid routing, public access and the Mini App.

```sh
python -u venom_runtime.py bot
```

Open the bot and send `/start`. Use `/models` to check availability. Provider limits apply even if your bot wallet has credits. To enable the Mini App, set `MINI_APP_ENABLED=1`, configure a trusted HTTPS origin for the local service on port 8765, set `MINI_APP_URL` and restart. See the [deployment guide](NEXUS_SETUP.md).

## Try a project

> Build a small Python expense tracker. Save entries in a local CSV, group totals by category and include two tests using fictional expenses.

1. Ask for the project in chat and inspect the generated files.
2. Save a checkpoint in the workspace before requesting a new feature.
3. Ask for a monthly summary. Compare the changes or restore the checkpoint.

Review generated code before running it. Prompts and selected file contents can go to external providers. Keep real financial data and credentials out of demos.

## Inside the bot

| Area | Start here | What to trace |
| --- | --- | --- |
| Telegram | [bot.py](bot.py) | Commands, chat and delivery |
| Model selection | [router.py](router.py) | Capability checks, pricing and request limits |
| Workspace | [nexus.py](nexus.py) | Checkpoints and saved preferences |
| Mini App | [mini_server.py](mini_server.py) · [frontend](miniapp/) | Authentication and the browser interface |
| Credits | [wallet.py](wallet.py) · [commerce.py](commerce.py) | Balances and Telegram Stars purchases |

**Release scope** · V8.3 Liquid frontend with the V8 Nexus backend from the original archive. Later local routing experiments are outside this release. Optional workers and live payments need separate configuration and testing.

## Development

Run `python -m unittest discover -q` from the repository root in a clean checkout. The same command runs in GitHub Actions on Python 3.12 and 3.13.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Report a bug](https://github.com/cashy349-bit/venom-studio/issues/new?template=bug.md)
