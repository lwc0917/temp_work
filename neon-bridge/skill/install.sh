#!/usr/bin/env bash
# Installs the with-neon skill for the agents found on this machine.
#   bash skill/install.sh            install
#   bash skill/install.sh --remove   uninstall
# The skill folder is self-contained (SKILL.md + nb.py). Nothing is written
# into any git repository.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT="$(dirname "$HERE")"
TARGETS=("$HOME/.claude/skills" "$HOME/.agents/skills" "$HOME/.gemini/skills")
CMD_DIR="$HOME/.gemini/commands"

if [ "${1:-}" = "--remove" ]; then
  for t in "${TARGETS[@]}"; do
    if [ -d "$t/with-neon" ]; then rm -rf "$t/with-neon"; echo "removed  $t/with-neon"; fi
  done
  if [ -f "$CMD_DIR/with_neon.toml" ]; then rm -f "$CMD_DIR/with_neon.toml"; echo "removed  $CMD_DIR/with_neon.toml"; fi
  echo "NB_INSTALL_OK removed"
  exit 0
fi

count=0
first=""
for t in "${TARGETS[@]}"; do
  # install only for agents that are present (their config folder exists)
  if [ ! -d "$(dirname "$t")" ]; then continue; fi
  dest="$t/with-neon"
  mkdir -p "$dest"
  cp "$KIT/scripts/nb.py" "$dest/nb.py"
  sed "s|__NB__|$dest/nb.py|g" "$HERE/with-neon/SKILL.md" > "$dest/SKILL.md"
  echo "installed $dest"
  count=$((count + 1))
  if [ -z "$first" ]; then first="$dest"; fi
done
if [ "$count" -eq 0 ]; then
  echo "NB_INSTALL_STOP: no agent config folder found (~/.claude, ~/.agents, ~/.gemini)"
  exit 1
fi
if [ -d "$HOME/.gemini" ]; then
  mkdir -p "$CMD_DIR"
  gem="$HOME/.gemini/skills/with-neon/SKILL.md"
  sed "s|__SKILL__|$gem|g" "$HERE/with_neon.toml" > "$CMD_DIR/with_neon.toml"
  echo "installed $CMD_DIR/with_neon.toml  (Gemini CLI: /with_neon)"
fi
echo
echo "Optional, for always-on use: paste this into your AGENTS.md / GEMINI.md / CLAUDE.md"
echo "------------------------------------------------------------"
sed "s|__SKILL__|$first/SKILL.md|g" "$HERE/AGENTS-snippet.md"
echo "------------------------------------------------------------"
echo "NB_INSTALL_OK skills=$count"
