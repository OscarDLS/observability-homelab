#!/usr/bin/env bash
# Incident drills. Break one thing, watch your dashboards and alerts, then fix it.
# Usage: ./scripts/break-things.sh errors|latency|cpu|redis|app
set -u
APP_URL="${APP_URL:-http://localhost:5000}"

case "${1:-}" in
  errors)
    echo "Sending 300 requests to /error over about 1 minute..."
    for i in $(seq 1 300); do curl -s -o /dev/null "$APP_URL/error"; sleep 0.2; done
    ;;
  latency)
    echo "Sending one /slow request per second for 6 minutes..."
    for i in $(seq 1 360); do curl -s -o /dev/null "$APP_URL/slow" & sleep 1; done
    wait
    ;;
  cpu)
    command -v stress-ng >/dev/null || { echo "Install it first: sudo apt install -y stress-ng"; exit 1; }
    echo "Maxing out every CPU for 8 minutes..."
    stress-ng --cpu 0 --timeout 8m
    ;;
  redis)
    docker stop redis
    echo "Redis is down. Fix it with: docker start redis"
    ;;
  app)
    docker stop app
    echo "The app is down. Fix it with: docker start app"
    ;;
  *)
    echo "Usage: $0 errors|latency|cpu|redis|app"
    exit 1
    ;;
esac
