#!/bin/sh
# Crée un lanceur avec icône dans le menu des applications (et sur le Bureau).
DIR="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/applications"
mkdir -p "$DEST"
FICHIER="$DEST/cw-word-trainer.desktop"
cat > "$FICHIER" << EOF
[Desktop Entry]
Type=Application
Name=CW Word Trainer
Comment=Apprendre à lire la télégraphie au son
Exec=python3 "$DIR/cw_word_trainer.py"
Path=$DIR
Icon=$DIR/icone/icone.png
Terminal=false
Categories=Education;HamRadio;
EOF
chmod +x "$FICHIER"
BUREAU="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$BUREAU" ]; then
    cp "$FICHIER" "$BUREAU/CW Word Trainer.desktop"
    chmod +x "$BUREAU/CW Word Trainer.desktop"
    gio set "$BUREAU/CW Word Trainer.desktop" metadata::trusted true 2>/dev/null
fi
echo "Lanceur créé : CW Word Trainer (menu des applications et Bureau)."
