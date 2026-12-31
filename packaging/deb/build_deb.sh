#!/usr/bin/env bash
set -euo pipefail

# Használat:
#   packaging/deb/build_deb.sh stable    -> build/retro-game-launcher.deb
#   packaging/deb/build_deb.sh preview   -> build/retro-game-launcher-preview.deb
#
# Csatorna nélkül az ág dönt: "main" -> stable, "preview" -> preview, más ágon
# kötelező megadni. Az ág a BUILD_BRANCH változóból (Build-GUI, git archive), ennek
# hiányában az aktuális git-ágból jön.
#
# A stabil (retro-game-launcher) és az előzetes (retro-game-launcher-preview) csomag
# külön csomagnév, programmappa, parancs, menübejegyzés és adatmappa alatt fut, ezért
# egymás mellé telepíthető, nem írják felül egymást. A csatornát a csomagba kerülő
# apps/channel.py másolatába írjuk (a repóban az mindig "dev").

# Mindig a projekt gyökeréből dolgozunk, akkor is,
# ha a scriptet a packaging mappából indítjuk.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

CHANNEL="${1:-}"

if [ -z "$CHANNEL" ]; then
  # A Build-GUI git-módban a "git archive" kimenetéből, .git nélküli ideiglenes mappában
  # futtat, ott a git nem tudja az ágat: az ág nevét a BUILD_BRANCH változóban adja át.
  BRANCH="${BUILD_BRANCH:-}"

  if [ -z "$BRANCH" ]; then
    BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
  fi

  case "$BRANCH" in
    main) CHANNEL="stable" ;;
    preview) CHANNEL="preview" ;;
    *)
      echo "HIBA: a(z) '$BRANCH' ágon add meg a csatornát: build_deb.sh stable|preview" >&2
      exit 1
      ;;
  esac
fi

if [ "$CHANNEL" != "stable" ] && [ "$CHANNEL" != "preview" ]; then
  echo "HIBA: ismeretlen csatorna: $CHANNEL (stable vagy preview)" >&2
  exit 1
fi

# A nevek egy helyről, az apps/channel.py-ból jönnek.
read -r PACKAGE_NAME APP_ID < <(python3 -c "
from apps.channel import app_id, package_name
print(package_name('$CHANNEL'), app_id('$CHANNEL'))
")
DISPLAY_NAME="$(python3 -c "from apps.channel import display_name; print(display_name('$CHANNEL'))")"

# Csomagverzió: a stabilé az APP_VERSION, a preview-é ennél kisebbnek számító, időbélyeges
# változat (pl. 0.4.1~preview202611141530), így minden új preview-build frissítésnek számít.
BASE_VERSION="$(python3 -c 'from apps.version_info import APP_VERSION; print(APP_VERSION)')"

if [ "$CHANNEL" = "preview" ]; then
  VERSION="${BASE_VERSION}~preview$(date +%Y%m%d%H%M)"
else
  VERSION="$BASE_VERSION"
fi

# Ide épül fel a csomag (belső staging mappa, csak build közben kell).
BUILD_DIR="build/${PACKAGE_NAME}_staging"

# A végleges .deb -- fix nevű, verziószám nélkül, hogy a letöltési link ne változzon.
OUTPUT_FILE="build/${PACKAGE_NAME}.deb"

TEMPLATE_ID="io.github.szabogergely26.RetroGameLauncher"

echo "Projekt gyökér: $PROJECT_ROOT"
echo "Csatorna: $CHANNEL"
echo "Csomag neve: $PACKAGE_NAME"
echo "Azonosító: $APP_ID"
echo "Verzió: $VERSION"
echo "Kimeneti fájl: $OUTPUT_FILE"

# Csak ennek a csomagnak a korábbi buildje törlődik (a másik csatornáé marad).
rm -rf "$BUILD_DIR" "$OUTPUT_FILE"
mkdir -p build
mkdir -p "${BUILD_DIR}/DEBIAN"
mkdir -p "${BUILD_DIR}/usr/share/${PACKAGE_NAME}"
mkdir -p "${BUILD_DIR}/usr/bin"
mkdir -p "${BUILD_DIR}/usr/share/applications"
mkdir -p "${BUILD_DIR}/usr/share/icons/hicolor/256x256/apps"
mkdir -p "${BUILD_DIR}/usr/share/metainfo"

# Programfájlok bemásolása a csomag /usr/share alatti saját mappájába.
cp -r apps "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/"
cp main.py "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/"
cp requirements.txt "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/"

# Az ismert játékok borító- és ikonképei (apps/core/covers.py): így egy üres
# játéklistával telepített programban is megvannak, nem kell külön tallózni.
for folder in cover icons assets; do
  if [ -d "$folder" ]; then
    cp -r "$folder" "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/"
  fi
done
find "${BUILD_DIR}/usr/share/${PACKAGE_NAME}" -name "__pycache__" -type d -prune -exec rm -rf {} +

# A verzió beírása a csomagba kerülő másolatba (a telepített programban nincs git).
sed -i "s/^_FROZEN_VERSION = \"\"$/_FROZEN_VERSION = \"${BASE_VERSION}\"/" \
  "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/apps/version_info.py"
grep -q "^_FROZEN_VERSION = \"${BASE_VERSION}\"$" "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/apps/version_info.py" \
  || { echo "HIBA: a verzió nem írható be az apps/version_info.py-ba" >&2; exit 1; }

# A csatorna beírása a csomagba kerülő másolatba.
sed -i "s/^CHANNEL = \"dev\"$/CHANNEL = \"${CHANNEL}\"/" \
  "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/apps/channel.py"
grep -q "^CHANNEL = \"${CHANNEL}\"$" "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/apps/channel.py" \
  || { echo "HIBA: a csatorna nem írható be az apps/channel.py-ba" >&2; exit 1; }

# Debian control fájl: csomagnév, verzió, leírás.
cp packaging/debian/control.template "${BUILD_DIR}/DEBIAN/control"
sed -i "s/^Package: .*/Package: ${PACKAGE_NAME}/" "${BUILD_DIR}/DEBIAN/control"
sed -i "s/^Version: .*/Version: ${VERSION}/" "${BUILD_DIR}/DEBIAN/control"
sed -i "s/^Description: .*/Description: ${DISPLAY_NAME}/" "${BUILD_DIR}/DEBIAN/control"

if [ "$CHANNEL" = "preview" ]; then
  printf ' .\n Ez az előzetes (preview) változat: a stabil retro-game-launcher\n csomag mellé telepíthető, saját adatmappát használ\n (~/.local/share/retro-game-launcher-preview).\n' \
    >> "${BUILD_DIR}/DEBIAN/control"
fi

# .desktop indító: a csatorna saját azonosítójával, nevével és parancsával.
sed -e "s/^Name=.*/Name=${DISPLAY_NAME}/" \
    -e "s/^Exec=.*/Exec=${PACKAGE_NAME}/" \
    -e "s/^Icon=.*/Icon=${APP_ID}/" \
    "packaging/debian/${TEMPLATE_ID}.desktop" \
    > "${BUILD_DIR}/usr/share/applications/${APP_ID}.desktop"

# Parancssori wrapper (a csomag saját programmappájába lép).
cat > "${BUILD_DIR}/usr/bin/${PACKAGE_NAME}" <<EOF_BIN
#!/bin/sh
cd /usr/share/${PACKAGE_NAME} || exit 1
exec python3 main.py "\$@"
EOF_BIN

# Alkalmazásikon a csatorna azonosítójával.
cp packaging/icons/retro-game-launcher.png \
  "${BUILD_DIR}/usr/share/icons/hicolor/256x256/apps/${APP_ID}.png"

# AppStream metainfo: azonosító, név, indító és verzió.
sed -e "s|<id>${TEMPLATE_ID}</id>|<id>${APP_ID}</id>|" \
    -e "s|<name>Retro Game Launcher</name>|<name>${DISPLAY_NAME}</name>|" \
    -e "s|${TEMPLATE_ID}.desktop|${APP_ID}.desktop|" \
    -e "s/release version=\"[^\"]*\"/release version=\"${VERSION}\"/" \
    "packaging/debian/${TEMPLATE_ID}.metainfo.xml" \
    > "${BUILD_DIR}/usr/share/metainfo/${APP_ID}.metainfo.xml"

# MEGJEGYZÉS: a csomag tudatosan NEM tartalmaz APT szoftverforrást és kulcsot
# (/etc/apt/sources.list.d, /usr/share/keyrings), és nem függ GitHubtól sem:
# a telepítés helyi .deb-ből történik.
#   sudo apt install ./build/retro-game-launcher.deb
#   sudo apt install ./build/retro-game-launcher-preview.deb

# Mellékelt Wine-verziók (packaging/runners/*.tar.xz, nem része a git repónak, nagy fájlok).
# A program ezekből csomagolja ki a ~/Games/runners mappába, így a weboldaltól függetlenül,
# internet nélkül is telepíthető a játékokhoz kért Wine.
if compgen -G "packaging/runners/*.tar.xz" > /dev/null; then
  mkdir -p "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/runners"
  cp packaging/runners/*.tar.xz "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/runners/"
  echo "==> Mellékelt Wine-verziók:"
  ls -1 "${BUILD_DIR}/usr/share/${PACKAGE_NAME}/runners/"
else
  echo "==> Nincs mellékelt Wine-verzió (packaging/runners/ üres), a program letölti, ha kell."
fi

# Jogosultságok: könyvtárak 755, fájlok 644, a wrapper futtatható.
find "${BUILD_DIR}" -type d -exec chmod 755 {} +
find "${BUILD_DIR}" -type f -exec chmod 644 {} +
chmod 755 "${BUILD_DIR}/usr/bin/${PACKAGE_NAME}"

# .deb csomag elkészítése -- a fájlok tulajdonosa root.
dpkg-deb --root-owner-group --build "${BUILD_DIR}" "${OUTPUT_FILE}"

echo
echo "Elkészült:"
echo "$OUTPUT_FILE"
