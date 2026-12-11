#!/bin/bash -eu
# Build the `campus` data pack: Minetest Game + a singlenode world carrying the campus mod.
# Usage: pack.sh <out.pack>
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(readlink -f "$1")"
STAGE="$(mktemp -d)"
trap 'rm -rf "$ROOT"' EXIT

ROOT="$STAGE"; STAGE="$STAGE/luanti"
mkdir -p "$STAGE/games" "$STAGE/worlds/njupt/worldmods"
cp -a "${MTG:-$HERE/dl/src/minetest_game-master}" "$STAGE/games/minetest_game"
rm -rf "$STAGE/games/minetest_game/utils" "$STAGE/games/minetest_game/.git"*
cp -a "$HERE/mods/campus" "$STAGE/worlds/njupt/worldmods/campus"

cat > "$STAGE/worlds/njupt/world.mt" <<EOF
gameid = minetest_game
world_name = 南邮仙林
backend = sqlite3
player_backend = sqlite3
auth_backend = sqlite3
mod_storage_backend = sqlite3
creative_mode = false
enable_damage = true
EOF
printf 'mg_name = singlenode\nseed = 1\n[end_of_params]\n' > "$STAGE/worlds/njupt/map_meta.txt"

( cd "$ROOT" && tar cf - luanti ) | zstd -q --ultra -22 -f -o "$OUT"
ls -la "$OUT"
