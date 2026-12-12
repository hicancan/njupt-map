#!/bin/sh
# Capture output from only the launched review browser into a fresh local virtual speaker.
# Never enumerate input devices, open a microphone, or play a supplied sound.
set -eu
out=$(realpath "$WORLD_EVIDENCE_DIR")
priv=$(mktemp -d)
chmod 700 "$priv"
mkdir "$priv/runtime" "$priv/config" "$priv/state"
chmod 700 "$priv/runtime" "$priv/config" "$priv/state"
export PULSE_RUNTIME_PATH="$priv/runtime" PULSE_STATE_PATH="$priv/state" XDG_CONFIG_HOME="$priv/config"
export PULSE_SERVER="unix:$priv/native" PULSE_SINK=campus_review
pulsepid= recpid=
cleanup() { if [ -n "$recpid" ]; then kill "$recpid" 2>/dev/null || :; wait "$recpid" 2>/dev/null || :; fi; if [ -n "$pulsepid" ]; then kill "$pulsepid" 2>/dev/null || :; wait "$pulsepid" 2>/dev/null || :; fi; }
trap cleanup EXIT INT TERM
pulseaudio -n --daemonize=no --use-pid-file=no --exit-idle-time=-1 --disable-shm --load="module-native-protocol-unix socket=$priv/native auth-anonymous=1" --load="module-null-sink sink_name=campus_review rate=48000 channels=2" >"$out/pulse.log" 2>&1 & pulsepid=$!
i=0; until pactl -s "$PULSE_SERVER" info >/dev/null 2>&1; do i=$((i+1)); [ "$i" -lt 50 ] || exit 2; sleep .12; done
pactl -s "$PULSE_SERVER" list short sinks > "$out/virtual-output.txt"
parec -s "$PULSE_SERVER" -d campus_review.monitor --format=s16le --rate=48000 --channels=2 --latency-msec=75 > "$out/native-game.s16le" & recpid=$!
date -u +%s.%N > "$out/record-start.txt"
"$@"
