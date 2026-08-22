#!/usr/bin/env bash
# Launch a persistent, human-driven Chrome window that we can also read through CDP.
# The profile dir keeps the Reddit login across restarts. Travis logs in by hand.
set -uo pipefail
PROJ="/mnt/projects/dev/reddit-dating"
PORT="${RDT_CDP_PORT:-9333}"
PROFILE="$PROJ/chrome-profile"

if curl -s --max-time 2 "http://127.0.0.1:$PORT/json/version" >/dev/null 2>&1; then
  echo "already-running port=$PORT"
  curl -s "http://127.0.0.1:$PORT/json/version" | head -c 400; echo
  exit 0
fi

export DISPLAY="${DISPLAY:-:1}"
setsid nohup /usr/bin/google-chrome \
  --user-data-dir="$PROFILE" \
  --remote-debugging-port="$PORT" \
  --remote-allow-origins="http://127.0.0.1:$PORT" \
  --no-first-run --no-default-browser-check \
  --disable-features=Translate,MediaRouter \
  --window-size=1400,1000 \
  "https://www.reddit.com/login/" \
  >"$PROJ/evidence/chrome.log" 2>&1 &
echo "launched pid=$! port=$PORT profile=$PROFILE"
