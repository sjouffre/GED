#!/usr/bin/env bash
# Construit le paquet Debian classeur_<version>_all.deb
# Usage : ./packaging/debian/build_deb.sh   (depuis la racine du projet)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT_DIR"

VERSION="$(python3 -c 'import re;print(re.search(r"version = \"(.*)\"", open("pyproject.toml").read()).group(1))')"
PKG="packaging/debian/pkg"
OUT="classeur_${VERSION}_all.deb"

rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/lib/classeur" "$PKG/usr/share/applications" "$PKG/usr/share/doc/classeur"

cp -r classeur "$PKG/usr/lib/classeur/"
find "$PKG/usr/lib/classeur" -name '__pycache__' -type d -prune -exec rm -rf {} +
cp packaging/debian/classeur "$PKG/usr/bin/classeur"
chmod 755 "$PKG/usr/bin/classeur"
cp packaging/debian/classeur.desktop "$PKG/usr/share/applications/"
for SIZE in 48 128 256; do
  mkdir -p "$PKG/usr/share/icons/hicolor/${SIZE}x${SIZE}/apps"
  cp "packaging/debian/icons/${SIZE}/classeur.png" "$PKG/usr/share/icons/hicolor/${SIZE}x${SIZE}/apps/classeur.png"
done
cp README.md "$PKG/usr/share/doc/classeur/README.md"
cp packaging/debian/desinstaller.sh "$PKG/usr/share/doc/classeur/desinstaller.sh"
chmod 755 "$PKG/usr/share/doc/classeur/desinstaller.sh"
sed "s/^Version: .*/Version: ${VERSION}/" packaging/debian/control > "$PKG/DEBIAN/control"

cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 755 "$PKG/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "$PKG" "$OUT"
echo "Paquet créé : $ROOT_DIR/$OUT"
echo "Installation : sudo dpkg -i $OUT   (ou : sudo apt install ./$OUT)"
