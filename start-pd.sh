#!/bin/bash
# Start Pure Data (DIY Synth) on Arduino UNO Q + UNO Media Carrier
# Simultaneous dual output:
#   1. Local 3.5 mm Headphones via ALSA S16_LE (plughw:0,0, 48000 Hz)
#   2. Network Audio-over-IP via Ableton Link Audio (Void-LinkAudio, [block~ 512])
#
# Usage:
#   ./start-pd.sh                                          # Uses link.conf (default: UNO-Q / DIY-Synth)
#   ./start-pd.sh --peer UNO-Q-2 --channel Percusion       # Custom Ableton Link peer & channel name
#   ./start-pd.sh --output lineout                         # UNO Media Carrier Line Out   (hw:0,1)
#   ./start-pd.sh --output earphones                       # UNO Media Carrier Ear Out    (hw:0,1)
#   ./start-pd.sh --output hdmi                            # HDMI audio output            (hw:0,3)
#   ./start-pd.sh --output bt                              # PipeWire/JACK Bluetooth A2DP
#   ./start-pd.sh --gui                                    # Open Pure Data GUI (requires DISPLAY)

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PATCH_DIR="$SCRIPT_DIR/pd"
CARD_NAME="Arduino-Imola-HPH-LOUT"

# Load defaults from link.conf if present
LINK_PEER="${LINK_PEER:-UNO-Q}"
LINK_CHANNEL="${LINK_CHANNEL:-DIY-Synth}"
HPH_DIGITAL_VOL="${HPH_DIGITAL_VOL:-70}"
HPH_ANALOG_VOL="${HPH_ANALOG_VOL:-6}"
if [ -f "$SCRIPT_DIR/link.conf" ]; then
    # shellcheck disable=SC1091
    . "$SCRIPT_DIR/link.conf"
fi

OUTPUT="headphones"
USE_GUI=0
FORCE_MAC=""

while [ $# -gt 0 ]; do
    case "$1" in
        --output|-o)  shift; OUTPUT="${1:-headphones}" ;;
        --peer|-p)    shift; LINK_PEER="${1:-$LINK_PEER}" ;;
        --channel|-c) shift; LINK_CHANNEL="${1:-$LINK_CHANNEL}" ;;
        --gui)        USE_GUI=1 ;;
        --bt)         OUTPUT="bt"; shift; FORCE_MAC="$1" ;;
        --no-bt)      OUTPUT="headphones" ;;
        -h|--help)
            sed -n '2,15p' "$0"
            exit 0
            ;;
        *) ;;
    esac
    shift
done

# Replace spaces with hyphens so Pure Data FUDI symbols stay single tokens
LINK_PEER="$(printf '%s' "$LINK_PEER" | tr ' ' '-')"
LINK_CHANNEL="$(printf '%s' "$LINK_CHANNEL" | tr ' ' '-')"

# Kill any previous Pure Data instance running this patch
if pkill -f "pd .*$PATCH_DIR/main.pd" 2>/dev/null || pkill -x pd 2>/dev/null; then
    sleep 0.8
fi

GUI_FLAG="-nogui"
if [ "$USE_GUI" -eq 1 ] && [ -n "${DISPLAY:-}" ]; then
    GUI_FLAG=""
fi

PD_INIT_MSG="; pd dsp 1 ; link_peer_set $LINK_PEER ; link_channel_set $LINK_CHANNEL"

if [ "$OUTPUT" = "bt" ]; then
    # ── PipeWire / JACK Bluetooth mode ───────────────────────────────────────
    jack_lsp()     { pw-link -o 2>/dev/null; pw-link -i 2>/dev/null; }
    jack_connect() { pw-link "$1" "$2" 2>/dev/null; }

    if [ -n "$FORCE_MAC" ]; then
        bluetoothctl connect "$FORCE_MAC" 2>/dev/null || true
        sleep 3
    fi

    echo "Starting Pure Data (PipeWire/JACK + Ableton Link Audio: $LINK_PEER / $LINK_CHANNEL)..."
    pw-jack pd $GUI_FLAG -jack -jackname pure_data -nojackconnect \
        -path "$PATCH_DIR" -path "$PATCH_DIR/externals" \
        -send "$PD_INIT_MSG" "$PATCH_DIR/main.pd" &
    PD_PID=$!

    for _ in $(seq 1 20); do
        sleep 0.5
        jack_lsp | grep -q "pure_data:output_1" && break
    done

    PORTS=$(jack_lsp)
    BT_L=$(echo "$PORTS" | grep -i "bluez" | grep -Ei "playback_FL|playback_1$" | head -1 | tr -d ' ')
    BT_R=$(echo "$PORTS" | grep -i "bluez" | grep -Ei "playback_FR|playback_2$" | head -1 | tr -d ' ')
    if [ -n "$BT_L" ] && [ -n "$BT_R" ]; then
        jack_connect "pure_data:output_1" "$BT_L" && jack_connect "pure_data:output_2" "$BT_R"
        echo "✓ Audio → Bluetooth: $BT_L / $BT_R"
    else
        echo "⚠ No Bluetooth playback ports found."
    fi
    wait $PD_PID
    exit $?
fi

# ── UNO Media Carrier ALSA UCM routing (clean S16_LE on Qualcomm DAC) ────────
ALSA_DEV="plughw:0,0"
UCM_VERB="Headphones"
UCM_DEV="Headphones"

case "$OUTPUT" in
    headphones|hph|hp)
        UCM_VERB="Headphones"
        UCM_DEV="Headphones"
        ALSA_DEV="plughw:0,0"
        ;;
    lineout|line|lo)
        UCM_VERB="LineOut"
        UCM_DEV="LineOut"
        ALSA_DEV="plughw:0,1"
        ;;
    earphones|ear|speaker)
        UCM_VERB="Earphones"
        UCM_DEV="Earphones"
        ALSA_DEV="plughw:0,1"
        ;;
    hdmi)
        UCM_VERB="HDMI"
        UCM_DEV="HDMI"
        ALSA_DEV="plughw:0,3"
        ;;
    *)
        echo "Unknown --output '$OUTPUT'. Valid values: headphones, lineout, earphones, hdmi, bt" >&2
        exit 1
        ;;
esac

# Wait up to 6s if PipeWire is temporarily holding card0 pcm0p
if [ "$ALSA_DEV" = "plughw:0,0" ] && [ -f /proc/asound/card0/pcm0p/sub0/status ]; then
    for _ in $(seq 1 12); do
        grep -q "^closed" /proc/asound/card0/pcm0p/sub0/status && break
        sleep 0.5
    done
fi

if command -v alsaucm >/dev/null 2>&1; then
    echo "Configuring UNO Media Carrier audio → $UCM_VERB ($ALSA_DEV)..."
    alsaucm -c "$CARD_NAME" set _verb "$UCM_VERB" set _enadev "$UCM_DEV" 2>/dev/null || \
        echo "⚠ alsaucm warning (continuing with ALSA device $ALSA_DEV)"
fi

# Set comfortable, ear-safe hardware gains (configurable via link.conf)
if command -v amixer >/dev/null 2>&1; then
    amixer -c 0 sset 'RX_RX0 Digital' "$HPH_DIGITAL_VOL" >/dev/null 2>&1 || true
    amixer -c 0 sset 'RX_RX1 Digital' "$HPH_DIGITAL_VOL" >/dev/null 2>&1 || true
    if [ "$UCM_VERB" = "Headphones" ]; then
        amixer -c 0 sset 'HPHL' "$HPH_ANALOG_VOL" unmute >/dev/null 2>&1 || true
        amixer -c 0 sset 'HPHR' "$HPH_ANALOG_VOL" unmute >/dev/null 2>&1 || true
    fi
fi

echo "Starting Pure Data → $ALSA_DEV + Ableton Link Audio ($LINK_PEER / $LINK_CHANNEL, UDP 7400, 48 kHz, DSP ON)..."
exec pd $GUI_FLAG \
    -alsa \
    -noadc \
    -alsaadd "$ALSA_DEV" \
    -audioaddoutdev "$ALSA_DEV" \
    -outchannels 2 \
    -r 48000 \
    -audiobuf 20 \
    -path "$PATCH_DIR" \
    -path "$PATCH_DIR/externals" \
    -send "$PD_INIT_MSG" \
    -stderr \
    "$PATCH_DIR/main.pd"
