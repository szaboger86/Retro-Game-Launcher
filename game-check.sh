#!/bin/bash
# Retro-Game-Launcher: játékokhoz szükséges rendszerelemek ellenőrzése/telepítése
# Cél: Debian 13 (trixie), Lenovo LOQ 83DX (AMD Phoenix3 iGPU + NVIDIA RTX 4050)

set -u

MISSING=()

is_installed() {
    dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"
}

# Hiányzó csomagok összegyűjtése: check_pkgs "Megnevezés" csomag1 csomag2 ...
check_pkgs() {
    local label="$1"; shift
    echo ""
    echo ">> $label"
    local pkg
    for pkg in "$@"; do
        if is_installed "$pkg"; then
            echo "   OK       $pkg"
        else
            echo "   HIÁNYZIK $pkg"
            MISSING+=("$pkg")
        fi
    done
}

# --- Multiarch (i386) ---
echo ">> Multiarch (i386) támogatás..."
NEED_UPDATE=0
if ! dpkg --print-foreign-architectures | grep -qx i386; then
    echo "   Az i386 architektúra hiányzik, hozzáadjuk..."
    sudo dpkg --add-architecture i386 || { echo "HIBA: i386 hozzáadása sikertelen."; exit 1; }
    NEED_UPDATE=1
else
    echo "   OK"
fi

# --- Grafika: AMD iGPU (Mesa/Vulkan) + NVIDIA dGPU ---
check_pkgs "AMD iGPU (Mesa Vulkan)" \
    mesa-vulkan-drivers mesa-vulkan-drivers:i386 libgl1-mesa-dri:i386

check_pkgs "NVIDIA dGPU (32 bites Vulkan/GL a Wine-hoz)" \
    nvidia-driver nvidia-driver-libs:i386 nvidia-vulkan-icd:i386

# --- Wine (Debian saját csomagjai, nem WineHQ) ---
check_pkgs "Wine (Debian)" \
    wine wine64 wine32:i386 libwine:i386 winetricks fonts-wine

# --- Hang / MIDI (pl. DCCD002) ---
check_pkgs "MIDI szoftveres szintetizátor" \
    fluidsynth fluid-soundfont-gm alsa-utils

# --- ISO kezelés ---
check_pkgs "ISO felcsatolás" fuseiso

# --- Teljesítmény ---
check_pkgs "Feral GameMode" gamemode

if [ "$NEED_UPDATE" -eq 1 ] || [ "${#MISSING[@]}" -gt 0 ]; then
    echo ""
    sudo apt update || echo "FIGYELEM: apt update sikertelen."
fi

if [ "${#MISSING[@]}" -gt 0 ]; then
    echo ""
    echo ">> Telepítendő: ${MISSING[*]}"
    # Ami nem létezik a tárolókban, azt kihagyjuk, hogy a többi települjön
    TO_INSTALL=()
    for pkg in "${MISSING[@]}"; do
        if apt-cache show "$pkg" >/dev/null 2>&1; then
            TO_INSTALL+=("$pkg")
        else
            echo "   KIHAGYVA (nincs a tárolókban): $pkg"
        fi
    done
    if [ "${#TO_INSTALL[@]}" -gt 0 ]; then
        sudo apt install -y "${TO_INSTALL[@]}" || { echo "HIBA: a telepítés sikertelen."; exit 1; }
    fi
else
    echo ""
    echo "Minden szükséges csomag telepítve van."
fi

# --- Hibrid grafika: tájékoztatás ---
echo ""
echo ">> Hibrid grafika (PRIME offload)"
echo "   Az NVIDIA GPU-n futtatáshoz a játék indítása előtt ezek a környezeti változók kellenek:"
echo "   __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia __VK_LAYER_NV_optimus=NVIDIA_only"
echo "   (GameMode-dal: gamemoderun <parancs>)"
