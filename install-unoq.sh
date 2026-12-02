#!/bin/bash
# ==============================================================================
# Instalador automático para Arduino UNO Q + UNO Media Carrier
# Pure Data 0.57+ + Ableton Link Audio (Void-LinkAudio) + Optimización Wi-Fi AoIP
#
# Uso en la Arduino UNO Q:
#   chmod +x install-unoq.sh
#   ./install-unoq.sh --peer UNO-Q-2 --channel Synth-2
#
# Opciones:
#   --peer <nombre>      Nombre visible de esta placa en Ableton Live (sin espacios)
#   --channel <nombre>   Nombre del canal Link Audio en Ableton Live (sin espacios)
#   --skip-upgrade       Omitir apt full-upgrade si el sistema ya está actualizado
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LINK_PEER="UNO-Q"
LINK_CHANNEL="DIY-Synth"
SKIP_UPGRADE=0
VOID_LINK_VERSION="v0.3.0"
VOID_LINK_URL="https://github.com/gluon/Void-LinkAudio/releases/download/${VOID_LINK_VERSION}/VoidLinkAudio-Pd-${VOID_LINK_VERSION}.zip"

while [ $# -gt 0 ]; do
    case "$1" in
        --peer|-p)      shift; LINK_PEER="${1:-UNO-Q}" ;;
        --channel|-c)   shift; LINK_CHANNEL="${1:-DIY-Synth}" ;;
        --skip-upgrade) SKIP_UPGRADE=1 ;;
        -h|--help)
            sed -n '2,14p' "$0"
            exit 0
            ;;
        *) echo "Opción desconocida: $1" >&2; exit 1 ;;
    esac
    shift
done

LINK_PEER="$(printf '%s' "$LINK_PEER" | tr ' ' '-')"
LINK_CHANNEL="$(printf '%s' "$LINK_CHANNEL" | tr ' ' '-')"

echo "================================================================"
echo " Arduino UNO Q — Instalador DIY Synth + Ableton Link Audio"
echo " Peer en Ableton : $LINK_PEER"
echo " Canal Link Audio: $LINK_CHANNEL"
echo "================================================================"

# 1. Verificar Debian trixie-backports (necesario para Pure Data >= 0.56-2)
if ! grep -rq "trixie-backports" /etc/apt/sources.list /etc/apt/sources.list.d/ 2>/dev/null; then
    echo "[1/6] Habilitando repositorio Debian trixie-backports..."
    sudo tee /etc/apt/sources.list.d/debian-backports.sources >/dev/null <<'EOF'
Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie-backports
Components: main contrib non-free non-free-firmware
Enabled: yes
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
else
    echo "[1/6] Repositorio trixie-backports ya habilitado."
fi

# 2. Actualizar índices y paquetes base + Pure Data 0.57+
echo "[2/6] Actualizando paquetes e instalando Pure Data (>= 0.57) + utilidades de audio/red..."
sudo apt-get update
if [ "$SKIP_UPGRADE" -eq 0 ]; then
    sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
fi
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    alsa-utils iw curl unzip git
sudo DEBIAN_FRONTEND=noninteractive apt-get -t trixie-backports install -y \
    puredata puredata-core puredata-common puredata-gui \
    puredata-extra puredata-utils puredata-doc puredata-dev puredata-gui-l10n

echo "   -> Versión instalada: $(pd -version 2>&1)"

# 3. Descargar e instalar Void-LinkAudio (linux-arm64)
echo "[3/6] Instalando Void-LinkAudio (${VOID_LINK_VERSION}, linux-arm64)..."
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
curl -fsSL "$VOID_LINK_URL" -o "$TMP_DIR/VoidLinkAudio-Pd.zip"
unzip -q "$TMP_DIR/VoidLinkAudio-Pd.zip" "VoidLinkAudio-Pd/linux-arm64/*" -d "$TMP_DIR"

mkdir -p "$SCRIPT_DIR/pd/externals" "$HOME/Documents/Pd/externals/VoidLinkAudio"
cp -a "$TMP_DIR/VoidLinkAudio-Pd/linux-arm64/." "$SCRIPT_DIR/pd/externals/"
cp -a "$TMP_DIR/VoidLinkAudio-Pd/linux-arm64/." "$HOME/Documents/Pd/externals/VoidLinkAudio/"

echo "   -> Verificando dependencias dinámicas del external:"
ldd "$SCRIPT_DIR/pd/externals/void.linkaudio.send~.pd_linux"

# 4. Guardar identidad personalizada para Ableton Live y ganancia segura en link.conf
echo "[4/6] Guardando configuración de identidad y volumen seguro en link.conf..."
cat <<EOF > "$SCRIPT_DIR/link.conf"
# Identidad de esta Arduino UNO Q en Ableton Live (Link Audio)
LINK_PEER="$LINK_PEER"
LINK_CHANNEL="$LINK_CHANNEL"

# Volumen seguro de audífonos en el UNO Media Carrier (ALSA card 0)
# 45 (-39 dB suave) | 60 (-24 dB medio) | 70 (-14 dB normal); HPHL/HPHR: 2..6
HPH_DIGITAL_VOL="70"
HPH_ANALOG_VOL="6"
EOF
chmod +x "$SCRIPT_DIR/start-pd.sh"

# 5. Optimizar Wi-Fi para Audio sobre IP (desactivar ahorro de energía) y RT audio
echo "[5/6] Desactivando ahorro de energía Wi-Fi y habilitando prioridad RT de audio..."
sudo tee /etc/NetworkManager/conf.d/99-wifi-powersave-off.conf >/dev/null <<'EOF'
[connection]
wifi.powersave = 2
EOF

ACTIVE_WIFI="$(nmcli -t -f NAME,TYPE connection show --active | awk -F: '$2=="802-11-wireless"{print $1; exit}')"
if [ -n "$ACTIVE_WIFI" ]; then
    echo "   -> Aplicando powersave=2 a la conexión Wi-Fi activa: $ACTIVE_WIFI"
    sudo nmcli connection modify "$ACTIVE_WIFI" 802-11-wireless.powersave 2 || true
fi
sudo iw dev wlan0 set power_save off 2>/dev/null || true

sudo tee /etc/security/limits.d/99-audio-rt.conf >/dev/null <<'EOF'
@audio   -  rtprio     95
@audio   -  memlock    unlimited
EOF

# 6. Prueba en seco de Pure Data (sin bloquear audio)
echo "[6/6] Validando carga de main.pd + void.linkaudio.send~..."
timeout 2 pd -nogui -noaudio -stderr \
    -path "$SCRIPT_DIR/pd" -path "$SCRIPT_DIR/pd/externals" \
    -send "; link_peer_set $LINK_PEER ; link_channel_set $LINK_CHANNEL" \
    -open "$SCRIPT_DIR/pd/main.pd" 2>&1 || true

BOARD_IP="$(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1)"
echo ""
echo "================================================================"
echo " ¡Instalación completada!"
echo "================================================================"
echo " 1. Inicia la app web desde Arduino App Lab (o 'arduino-app-cli app start')."
echo " 2. Lanza el motor de audio Pure Data:"
echo "      nohup $SCRIPT_DIR/start-pd.sh > /tmp/diy-synth-pd.log 2>&1 &"
echo " 3. Abre la interfaz estilo Pure Data en:"
echo "      http://${BOARD_IP:-<IP-DE-TU-UNO-Q>}:7000"
echo " 4. En Ableton Live 12.4+:"
echo "      Settings -> Link, Tempo & MIDI -> Link ON + Start Stop Sync ON + Link Audio ON"
echo "      Pista de Audio -> Audio From: Link Audio -> $LINK_PEER / $LINK_CHANNEL (Monitor: In)"
echo "================================================================"
