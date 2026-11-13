#!/bin/bash
# Crysis telepítése és indítása tisztán Wine-nal (Lutris és Retro-Game-Launcher nélkül), teszteléshez.
# A beállítások a Crysis_telepítése.odt jegyzetet és a 2026-11-13-i ThinkPad-teszt eredményét követik:
#   Wine 10.8-staging + Bin64/Crysis.exe  -> működik
#   dw-proton (Wine 11) + Bin64/Crysis64.exe -> működik (a Crysis.exe indító ott nem megy)
#
# Használat:
#   ./crysis-wine-teszt.sh install /utvonal/setup.exe   -> telepítés (prefix létrehozása, DXVK, winxp64)
#   ./crysis-wine-teszt.sh                              -> Bin64/Crysis.exe indítása
#   ./crysis-wine-teszt.sh 32                           -> Bin32/Crysis.exe indítása
#
# Környezeti változók:
#   GPU=amd | nvidia     -> melyik GPU-n fusson (alapból: a Vulkan-betöltő választ)
#                           nvidia: PRIME offload a hibrid gépeken (pl. Lenovo LOQ)
#   WINE_VER=...         -> Wine a ~/Games/runners mappából (alap: wine-10.8-staging-amd64)
#                           ha nincs ott, a szkript letölti (Kron4ek/Wine-Builds, ~71 MB)
#   PREFIX=...           -> Wine-prefix (alap: ~/Games/crysis)
#   EXE=Crysis64.exe     -> a 64 bites játék közvetlenül, a 32 bites indító nélkül
#   NO_DXVK=1            -> DXVK nélkül (a Wine saját wined3d-je, OpenGL)

export WINEPREFIX="${PREFIX:-$HOME/Games/crysis}"
WINE_VER="${WINE_VER:-wine-10.8-staging-amd64}"
RUNNERS_DIR="${RUNNERS_DIR:-$HOME/Games/runners}"
RUNNER="$RUNNERS_DIR/$WINE_VER"
DXVK_VER=2.6.2
DXVK_DIR="${DXVK_DIR:-$RUNNERS_DIR/dxvk-$DXVK_VER}"

# Ha hiányzik a Wine 10.8-staging, letölti (Lutris nem kell hozzá)
if [ ! -x "$RUNNER/bin/wine" ] && [ ! -x "$RUNNER/files/bin/wine" ] \
   && [ "$WINE_VER" = "wine-10.8-staging-amd64" ]; then
    echo "Wine letöltése (kb. 71 MB): $RUNNER"
    mkdir -p "$RUNNERS_DIR" || exit 1
    curl -fL "https://github.com/Kron4ek/Wine-Builds/releases/download/10.8/$WINE_VER.tar.xz" \
        | tar -xJ -C "$RUNNERS_DIR" || { echo "HIBA: a letöltés nem sikerült"; exit 1; }
fi

# Proton-alapú buildeknél (pl. dw-proton) a wine a files/bin alatt van
if [ -x "$RUNNER/bin/wine" ]; then
    WINE="$RUNNER/bin/wine"
    WINESERVER="$RUNNER/bin/wineserver"
elif [ -x "$RUNNER/files/bin/wine" ]; then
    WINE="$RUNNER/files/bin/wine"
    WINESERVER="$RUNNER/files/bin/wineserver"
else
    echo "HIBA: nincs ilyen Wine: $RUNNER"
    exit 1
fi

# --- Közös környezet ---

# A jegyzet szerint kritikus: Esync/Fsync nélkül (a telepítő is csak így indul)
export WINEESYNC=0
export WINEFSYNC=0
export WINE_LARGE_ADDRESS_AWARE=1
export SDL_VIDEODRIVER=x11
export WINEDEBUG="${WINEDEBUG:-err+all,fixme-all}"

case "${GPU:-}" in
    amd)
        export VK_DRIVER_FILES=/usr/share/vulkan/icd.d/radeon_icd.json
        ;;
    nvidia)
        export __NV_PRIME_RENDER_OFFLOAD=1
        export __GLX_VENDOR_LIBRARY_NAME=nvidia
        export __VK_LAYER_NV_optimus=NVIDIA_only
        export VK_DRIVER_FILES=/usr/share/vulkan/icd.d/nvidia_icd.json
        ;;
    "") ;;
    *) echo "HIBA: ismeretlen GPU érték: $GPU (amd vagy nvidia)"; exit 1 ;;
esac

install_dxvk() {
    # Symlink a DXVK DLL-ekre (64 bit: system32, 32 bit: syswow64)
    if [ ! -d "$DXVK_DIR/x64" ]; then
        echo "DXVK $DXVK_VER letöltése: $DXVK_DIR"
        mkdir -p "$RUNNERS_DIR" && curl -fL \
            "https://github.com/doitsujin/dxvk/releases/download/v$DXVK_VER/dxvk-$DXVK_VER.tar.gz" \
            | tar -xz -C "$RUNNERS_DIR" || { echo "HIBA: a DXVK letöltése nem sikerült (NO_DXVK=1-gyel DXVK nélkül is fut)"; return 1; }
    fi
    local f
    for f in d3d8 d3d9 d3d10core d3d11 dxgi; do
        ln -sf "$DXVK_DIR/x64/$f.dll" "$WINEPREFIX/drive_c/windows/system32/$f.dll"
        ln -sf "$DXVK_DIR/x32/$f.dll" "$WINEPREFIX/drive_c/windows/syswow64/$f.dll"
    done
    echo "DXVK telepítve: $DXVK_DIR"
}

# --- Telepítés ---

if [ "${1:-}" = "install" ]; then
    SETUP="${2:-}"
    [ -f "$SETUP" ] || { echo "Használat: $0 install /utvonal/setup.exe"; exit 1; }
    [ -e "$WINEPREFIX" ] && { echo "HIBA: a prefix már létezik: $WINEPREFIX"; exit 1; }

    echo "Prefix létrehozása: $WINEPREFIX ($("$WINE" --version))"
    export WINEARCH=win64
    WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree,mshtml=" "$WINE" wineboot -i || exit 1
    "$WINE" winecfg -v winxp64
    printf 'd3d9.maxAvailableMemory = 8192\n' > "$WINEPREFIX/drive_c/dxvk.conf"
    install_dxvk

    echo
    echo "A telepítő indul. A végén a Visual C++ csomagokat érdemes bejelölni."
    echo "Ha egy VC++ ablak 'Setup Successful' után nem záródik be / nem lép tovább,"
    echo "zárd be az ablakot; ha a telepítő akkor sem halad, másik terminálban:"
    echo "  pkill -f 'vcredist_x'"
    cd "$(dirname "$SETUP")" || exit 1
    WINEDLLOVERRIDES="winemenubuilder.exe=d" "$WINE" "$(basename "$SETUP")"
    "$WINESERVER" -w
    echo "Telepítés vége. Indítás: $0"
    exit 0
fi

# --- Indítás ---

GAME_DIR="$WINEPREFIX/drive_c/Program Files (x86)/Crytek/Crysis"
if [ "${1:-64}" = "32" ]; then
    BIN_DIR="$GAME_DIR/Bin32"
else
    BIN_DIR="$GAME_DIR/Bin64"
fi
case "${1:-}" in 32|64) shift ;; esac

if [ -z "${NO_DXVK:-}" ]; then
    export WINEDLLOVERRIDES="d3d9,d3d10core,d3d11,dxgi=n,b;winemenubuilder.exe=d"
    export DXVK_CONFIG_FILE="$WINEPREFIX/drive_c/dxvk.conf"
    export DXVK_HUD="${DXVK_HUD:-devinfo,fps,api}"
    export DXVK_LOG_PATH="$WINEPREFIX"
else
    export WINEDLLOVERRIDES="d3d9,d3d10core,d3d11,dxgi=b;winemenubuilder.exe=d"
fi

LOG="$WINEPREFIX/crysis-teszt.log"
EXE="${EXE:-Crysis.exe}"
echo "Wine: $("$WINE" --version)  |  GPU: ${GPU:-auto}  |  exe: $BIN_DIR/$EXE  |  napló: $LOG"

cd "$BIN_DIR" || exit 1
"$WINE" "$EXE" "$@" 2>&1 | tee "$LOG"
echo "Kilépési kód: ${PIPESTATUS[0]}"
