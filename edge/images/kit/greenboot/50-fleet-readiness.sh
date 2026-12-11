#!/bin/bash
# Required health check: Fleet Readiness must report ready within 90 seconds of this check starting.
# If it does not, greenboot marks the boot failed and bootc boots the previous image.
# The window is a deadline, not a try count: each try is capped at 3 seconds, so an app that accepts
# the connection and never answers (the bad release) cannot stretch it. greenboot runs this after the
# Edge Manager agent check, which takes about a minute, and a good release is ready by then: on the
# lab every good boot passed within a second.
deadline=$((SECONDS + 90))
while [ "$SECONDS" -lt "$deadline" ]; do
  if curl -fsS --max-time 3 -o /dev/null http://127.0.0.1:8080/q/health/ready; then
    exit 0
  fi
  sleep 5
done
echo "Fleet Readiness did not report ready within 90 seconds" >&2
exit 1
