#!/bin/zsh
set -eu

SCRIPT_DIR="${0:A:h}"
REPO_DIR="${SCRIPT_DIR:h}"
SERVICE_DIR="${AGENCY_DOC_BOT_SERVICE_DIR:-$HOME/.agency-document-organizer}"
LABEL="com.agency-document-organizer"
SOURCE_PLIST="$REPO_DIR/launchd/$LABEL.plist.template"
TARGET_DIR="$HOME/Library/LaunchAgents"
TARGET_PLIST="$TARGET_DIR/$LABEL.plist"

if [[ ! -f "$REPO_DIR/config.toml" ]]; then
  echo "Create config.toml from config.example.toml and validate a dry run first." >&2
  exit 1
fi

if [[ ! -f "$REPO_DIR/.env.local" ]]; then
  echo "Create .env.local from .env.example before installing the LaunchAgent." >&2
  exit 1
fi

mkdir -p "$SERVICE_DIR/logs" "$TARGET_DIR"
rsync -a --delete "$REPO_DIR/agency_doc_bot" "$SERVICE_DIR/"
cp "$REPO_DIR/pyproject.toml" "$SERVICE_DIR/pyproject.toml"
cp "$REPO_DIR/scripts/run_once.sh" "$SERVICE_DIR/run_once.sh"
cp "$REPO_DIR/config.toml" "$SERVICE_DIR/config.toml"
chmod +x "$SERVICE_DIR/run_once.sh"

if [[ ! -x "$SERVICE_DIR/.venv/bin/python" ]]; then
  python3 -m venv "$SERVICE_DIR/.venv"
fi
"$SERVICE_DIR/.venv/bin/python" -m pip install -e "$SERVICE_DIR"

if [[ -f "$REPO_DIR/google-token.json" ]]; then
  cp "$REPO_DIR/google-token.json" "$SERVICE_DIR/google-token.json"
fi

CLIENT_SECRET_FILE="$(awk -F= '/^GOOGLE_CLIENT_SECRET_FILE=/{gsub(/^[ \t"\047]+|[ \t"\047]+$/, "", $2); print $2; exit}' "$REPO_DIR/.env.local")"
if [[ -z "$CLIENT_SECRET_FILE" || ! -f "$CLIENT_SECRET_FILE" ]]; then
  echo "GOOGLE_CLIENT_SECRET_FILE must point to an existing OAuth client file." >&2
  exit 1
fi

CLIENT_SECRET_TARGET="$SERVICE_DIR/$(basename "$CLIENT_SECRET_FILE")"
cp "$CLIENT_SECRET_FILE" "$CLIENT_SECRET_TARGET"
sed \
  -e "s#^GOOGLE_CLIENT_SECRET_FILE=.*#GOOGLE_CLIENT_SECRET_FILE=$CLIENT_SECRET_TARGET#" \
  -e "s#^GOOGLE_TOKEN_FILE=.*#GOOGLE_TOKEN_FILE=$SERVICE_DIR/google-token.json#" \
  "$REPO_DIR/.env.local" > "$SERVICE_DIR/.env.local"

ESCAPED_HOME="$(printf '%s' "$HOME" | sed 's/[&|]/\\&/g')"
ESCAPED_SERVICE_DIR="$(printf '%s' "$SERVICE_DIR" | sed 's/[&|]/\\&/g')"
sed \
  -e "s|__HOME__|$ESCAPED_HOME|g" \
  -e "s|__SERVICE_DIR__|$ESCAPED_SERVICE_DIR|g" \
  "$SOURCE_PLIST" > "$TARGET_PLIST"

launchctl bootout "gui/$UID" "$TARGET_PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$TARGET_PLIST"
launchctl enable "gui/$UID/$LABEL"
launchctl kickstart -k "gui/$UID/$LABEL"

echo "Installed and started $LABEL"
