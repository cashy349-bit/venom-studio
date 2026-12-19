#!/data/data/com.termux/files/usr/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -f .env ]; then echo 'Create your private .env and configure it first.'; exit 1; fi
exec python bot.py
