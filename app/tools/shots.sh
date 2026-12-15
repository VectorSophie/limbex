#!/bin/bash
# Screenshots of the real app under a private Xvfb: app/tools/shots.sh <outdir> [state...]
# states: main kr export settings diag first (first = a fresh, empty app dir so the real first launch runs)
# Needs: Xvfb, a built build/app/limbex, LIMBEX_PYTHON pointing at a Python with limbex installed, an indexed game.
set -u
out=${1:?outdir}; shift
states=${*:-main kr export settings diag first}
here=$(cd "$(dirname "$0")/../.." && pwd)
exe=${LIMBEX_EXE:-$here/build/app/limbex}
mkdir -p "$out"
for s in $states; do
  D=:$((90 + RANDOM % 50))
  Xvfb $D -screen 0 1440x900x24 -nolisten tcp >/dev/null 2>&1 & X=$!
  sleep 1
  if [ "$s" = first ]; then
    fresh=$(mktemp -d); cp "${LIMBEX_APPDIR:-$HOME/.cache/limbex}/config.json" "$fresh/" 2>/dev/null
    DISPLAY=$D LIMBEX_APPDIR=$fresh LIMBEX_SHOT="$out/$s.png" LIMBEX_SHOT_AT=12 timeout 60 "$exe" >"$out/$s.log" 2>&1
    rm -rf "$fresh"
  else
    DISPLAY=$D LIMBEX_DEMO=$s LIMBEX_SHOT="$out/$s.png" timeout 120 "$exe" >"$out/$s.log" 2>&1
  fi
  echo "$s: $([ -f "$out/$s.png" ] && echo ok || echo 'no screenshot, see log')"
  kill $X 2>/dev/null; wait $X 2>/dev/null
done
