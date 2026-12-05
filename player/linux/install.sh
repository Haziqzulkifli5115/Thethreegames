#!/bin/sh
# AI Arcade @VERSION@ installer for Linux (x86-64). Installs for this user only: no root, no packages.
#
#   sh AI-Arcade-@VERSION@-linux-x64.run              install or update, then add "AI Arcade" to the applications menu
#   sh AI-Arcade-@VERSION@-linux-x64.run --uninstall  remove the program (your players and settings stay)
#
# Program: ~/.local/share/ai-arcade-app      Your data: ~/.local/share/ai-arcade (kept on update and uninstall)
set -eu
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA_HOME/ai-arcade-app"
MENU="$DATA_HOME/applications/ai-arcade.desktop"

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$DEST" "$MENU"
    echo "AI Arcade removed. Your players and settings are still in $DATA_HOME/ai-arcade (delete that folder to remove them)."
    exit 0
fi

if [ "$(uname -m)" != "x86_64" ]; then
    echo "This installer is for 64-bit Intel/AMD Linux (x86_64)." >&2
    exit 1
fi

echo "Installing AI Arcade @VERSION@ into $DEST ..."
WORK="$(mktemp -d "${TMPDIR:-/tmp}/ai-arcade.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
LINE=$(awk '/^__PAYLOAD_BELOW__$/ { print NR + 1; exit }' "$0")
tail -n +"$LINE" "$0" | tar -xzf - -C "$WORK"

# Swap the program folder in one step; the data folder is never touched.
mkdir -p "$DATA_HOME" "$DATA_HOME/applications"
rm -rf "$DEST.old"
[ -d "$DEST" ] && mv "$DEST" "$DEST.old"
mv "$WORK/AI Arcade" "$DEST"
rm -rf "$DEST.old"

sed "s|@APP@|$DEST|g" "$WORK/ai-arcade.desktop" > "$MENU"
chmod 644 "$MENU"
cat > "$DEST/ai-arcade" <<EOF
#!/bin/sh
exec "$DEST/python/bin/python3" "$DEST/code/player/launcher.py" "\$@"
EOF
chmod 755 "$DEST/ai-arcade"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true

echo "Done. Open \"AI Arcade\" from your applications menu, or run: $DEST/ai-arcade"
echo "On the first start it asks for your OpenAI API key."
exit 0
