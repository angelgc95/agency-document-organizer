#!/bin/zsh
set -eu

LABEL="com.agency-document-organizer"
TARGET_PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$UID" "$TARGET_PLIST" 2>/dev/null || true
rm -f "$TARGET_PLIST"

echo "Uninstalled $LABEL"
