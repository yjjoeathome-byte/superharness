#!/usr/bin/env bash
# install-launchd-ollama.sh — install ollama serve as a launchd service.
#
# This service must start BEFORE the watcher and orchestrator daemons.
# The watcher and orchestrator poll http://localhost:11434 on boot and degrade
# to rule-based mode if Ollama is unavailable.
#
# Usage:
#   bash install-launchd-ollama.sh [--model phi4-mini] [--uninstall]
#
# Requirements:
#   - ollama must be installed (brew install ollama)
#   - The model must already be pulled: ollama pull <model>

set -euo pipefail

LABEL="com.superharness.ollama"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
DEFAULT_MODEL="phi4-mini"

usage() {
  echo "Usage: $0 [--model <model>] [--uninstall]"
  echo "  --model    Ollama model to pre-warm (default: ${DEFAULT_MODEL})"
  echo "  --uninstall  Remove the launchd service"
  exit 1
}

MODEL="$DEFAULT_MODEL"
UNINSTALL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --model) MODEL="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown option: $1"; usage ;;
  esac
done

if [[ "$UNINSTALL" -eq 1 ]]; then
  echo "Uninstalling ${LABEL}..."
  launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Done."
  exit 0
fi

OLLAMA_BIN="$(command -v ollama 2>/dev/null || true)"
if [[ -z "$OLLAMA_BIN" ]]; then
  echo "Error: ollama not found on PATH. Install it with: brew install ollama"
  exit 1
fi

# Verify the model is pulled
if ! ollama list 2>/dev/null | grep -q "^${MODEL}"; then
  echo "Model '${MODEL}' not found locally. Pulling now..."
  ollama pull "${MODEL}"
fi

echo "Installing ${LABEL} → ${PLIST}"

cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>

  <key>ProgramArguments</key>
  <array>
    <string>${OLLAMA_BIN}</string>
    <string>serve</string>
  </array>

  <key>EnvironmentVariables</key>
  <dict>
    <key>HOME</key>
    <string>${HOME}</string>
    <key>PATH</key>
    <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin</string>
  </dict>

  <key>RunAtLoad</key>
  <true/>

  <key>KeepAlive</key>
  <true/>

  <key>StandardOutPath</key>
  <string>${HOME}/Library/Logs/superharness/${LABEL}.out.log</string>

  <key>StandardErrorPath</key>
  <string>${HOME}/Library/Logs/superharness/${LABEL}.err.log</string>
</dict>
</plist>
PLIST_EOF

mkdir -p "$HOME/Library/Logs/superharness"

# Load (or reload) the service
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo "Installed. Ollama serve running as ${LABEL}."
echo "Logs: ~/Library/Logs/superharness/${LABEL}.{out,err}.log"
echo ""
echo "Start order for superharness services:"
echo "  1. ${LABEL}                     (this script)"
echo "  2. com.superharness.orchestrator  (install-launchd-orchestrator.sh)"
echo "  3. com.superharness.inbox.*       (install-launchd-inbox-watcher.sh)"
