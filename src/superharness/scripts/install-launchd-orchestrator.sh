#!/usr/bin/env bash
# install-launchd-orchestrator.sh — install the superharness orchestrator daemon.
#
# The orchestrator daemon connects to phi4-mini (Ollama) for availability-first
# routing decisions. It degrades to round-robin if Ollama is unavailable.
#
# Start order:
#   1. com.superharness.ollama          (install-launchd-ollama.sh)
#   2. com.superharness.orchestrator    (this script)
#   3. com.superharness.inbox.*         (install-launchd-inbox-watcher.sh)
#
# Usage:
#   bash install-launchd-orchestrator.sh --project /path/to/project [--uninstall]

set -euo pipefail

usage() {
  echo "Usage: $0 --project <path> [--uninstall]"
  echo "  --project    Absolute path to the superharness project"
  echo "  --uninstall  Remove the launchd service for this project"
  exit 1
}

PROJECT_DIR=""
UNINSTALL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT_DIR="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown option: $1"; usage ;;
  esac
done

if [[ -z "$PROJECT_DIR" ]]; then
  echo "Error: --project is required"
  usage
fi

PROJECT_DIR="$(realpath "$PROJECT_DIR")"
SAFE_NAME="$(echo "$PROJECT_DIR" | tr '/' '-' | sed 's/^-//')"
LABEL="com.superharness.orchestrator.${SAFE_NAME}"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"

PYTHON_BIN="$(command -v python3 2>/dev/null || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "Error: python3 not found"
  exit 1
fi

# Prefer the interpreter from the project's watcher config if present
WATCHER_YAML="${PROJECT_DIR}/.superharness/watcher.yaml"
if [[ -f "$WATCHER_YAML" ]]; then
  CONFIGURED_PY="$(grep 'python_executable:' "$WATCHER_YAML" | awk '{print $2}' | tr -d '"' || true)"
  if [[ -n "$CONFIGURED_PY" && -x "$CONFIGURED_PY" ]]; then
    PYTHON_BIN="$CONFIGURED_PY"
  fi
fi

if [[ "$UNINSTALL" -eq 1 ]]; then
  echo "Uninstalling ${LABEL}..."
  launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Done."
  exit 0
fi

if [[ ! -d "${PROJECT_DIR}/.superharness" ]]; then
  echo "Error: ${PROJECT_DIR}/.superharness not found. Run 'shux init' first."
  exit 1
fi

LOG_DIR="$HOME/Library/Logs/superharness"
mkdir -p "$LOG_DIR"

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
    <string>${PYTHON_BIN}</string>
    <string>-m</string>
    <string>superharness.commands.daemon</string>
    <string>--project</string>
    <string>${PROJECT_DIR}</string>
    <string>--role</string>
    <string>orchestrator</string>
  </array>

  <key>EnvironmentVariables</key>
  <dict>
    <key>HOME</key>
    <string>${HOME}</string>
    <key>PATH</key>
    <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin:${HOME}/.local/bin</string>
    <key>SUPERHARNESS_ORCHESTRATOR_PROJECT</key>
    <string>${PROJECT_DIR}</string>
  </dict>

  <key>WorkingDirectory</key>
  <string>${PROJECT_DIR}</string>

  <key>RunAtLoad</key>
  <true/>

  <key>KeepAlive</key>
  <true/>

  <key>StandardOutPath</key>
  <string>${LOG_DIR}/${LABEL}.out.log</string>

  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/${LABEL}.err.log</string>
</dict>
</plist>
PLIST_EOF

launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo "Installed. Orchestrator daemon running as ${LABEL}."
echo "Project: ${PROJECT_DIR}"
echo "Python:  ${PYTHON_BIN}"
echo "Logs:    ${LOG_DIR}/${LABEL}.{out,err}.log"
