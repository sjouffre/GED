#!/usr/bin/env bash
# Construit le paquet Debian classeur_<version>_all.deb
# Usage : ./packaging/debian/build_deb.sh   (depuis la racine du projet)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT_DIR"

VERSION="$(python3 -c 'import re;print(re.search(r"version = \"(.*)\"", open("pyproject.toml").read()).group(1))')"
PKG="packaging/debian/pkg"
OUT="gribouilleged_${VERSION}_all.deb"

rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/lib/gribouilleged" "$PKG/usr/share/applications" "$PKG/usr/share/doc/gribouilleged"

cp -r gribouilleged "$PKG/usr/lib/gribouilleged/"
find "$PKG/usr/lib/gribouilleged" -name '__pycache__' -type d -prune -exec rm -rf {} +
cp packaging/debian/gribouilleged "$PKG/usr/bin/gribouilleged"
chmod 755 "$PKG/usr/bin/gribouilleged"
cp packaging/debian/gribouilleged.desktop "$PKG/usr/share/applications/"
for SIZE in 48 128 256; do
  mkdir -p "$PKG/usr/share/icons/hicolor/${SIZE}x${SIZE}/apps"
  cp "packaging/debian/icons/${SIZE}/gribouilleged.png" "$PKG/usr/share/icons/hicolor/${SIZE}x${SIZE}/apps/gribouilleged.png"
done
cp README.md "$PKG/usr/share/doc/gribouilleged/README.md"
cp packaging/debian/desinstaller.sh "$PKG/usr/share/doc/gribouilleged/desinstaller.sh"
chmod 755 "$PKG/usr/share/doc/gribouilleged/desinstaller.sh"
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
ln -sf /usr/bin/gribouilleged /usr/bin/classeur 2>/dev/null || true
exit 0
EOF
chmod 755 "$PKG/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "$PKG" "$OUT"
echo "Paquet créé : $ROOT_DIR/$OUT"
echo "Installation : sudo dpkg -i $OUT   (ou : sudo apt install ./$OUT)"
