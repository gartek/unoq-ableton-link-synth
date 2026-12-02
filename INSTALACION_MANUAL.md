# Instalación manual paso a paso (sin `install-unoq.sh`)

Esta guía desglosa exactamente todo lo que hace `./install-unoq.sh` por debajo, en caso de que quieras instalar cada componente de forma manual o entender paso a paso qué se configura en la Arduino UNO Q.

Todos los comandos se ejecutan en la **terminal integrada de Arduino App Lab**, después de haber completado los Pasos 1 a 4 de [README.md](README.md) (proyecto ya clonado en `~/ArduinoApps/diy-synth`).

---

## 1. Verificar el repositorio `trixie-backports`
Pure Data en Debian 13 estable es `0.55.2`, pero `Void-LinkAudio` exige Pure Data `0.56-2` o superior. `trixie-backports` provee Pure Data `0.57.0+`.

```bash
grep -r "trixie-backports" /etc/apt/sources.list /etc/apt/sources.list.d/ || \
sudo tee /etc/apt/sources.list.d/debian-backports.sources >/dev/null <<'EOF'
Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie-backports
Components: main contrib non-free non-free-firmware
Enabled: yes
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
```

---

## 2. Instalar Pure Data `0.57.0+` y utilidades de audio/red
```bash
sudo apt-get update
sudo apt-get install -y alsa-utils iw curl unzip
sudo apt-get -t trixie-backports install -y \
    puredata puredata-core puredata-common puredata-gui \
    puredata-extra puredata-utils puredata-doc puredata-dev puredata-gui-l10n

# Confirmar versión (debe ser Pd-0.57.0 o superior)
pd -version
```

---

## 3. Descargar e instalar `Void-LinkAudio` (`linux-arm64`)
Instala los externals nativos `[void.linkaudio.send~]` y `[void.linkaudio.receive~]` compilados sobre `github.com/ableton/link`:

```bash
curl -fsSL "https://github.com/gluon/Void-LinkAudio/releases/download/v0.3.0/VoidLinkAudio-Pd-v0.3.0.zip" -o /tmp/VoidLinkAudio-Pd.zip
unzip -q /tmp/VoidLinkAudio-Pd.zip "VoidLinkAudio-Pd/linux-arm64/*" -d /tmp/

mkdir -p ~/ArduinoApps/diy-synth/pd/externals ~/Documents/Pd/externals/VoidLinkAudio
cp -a /tmp/VoidLinkAudio-Pd/linux-arm64/. ~/ArduinoApps/diy-synth/pd/externals/
cp -a /tmp/VoidLinkAudio-Pd/linux-arm64/. ~/Documents/Pd/externals/VoidLinkAudio/
rm -rf /tmp/VoidLinkAudio-Pd /tmp/VoidLinkAudio-Pd.zip

# Verificar que no falte ninguna librería dinámica
ldd ~/ArduinoApps/diy-synth/pd/externals/void.linkaudio.send~.pd_linux
```

---

## 4. Configurar el nombre en Ableton Live y el volumen seguro (`link.conf`)
Cambia `UNO-Q-1` y `DIY-Synth` por el nombre único que quieras ver en Ableton Live (sin espacios), y ajusta el volumen de audífonos si lo prefieres más suave (`45`/`2` muy suave, `60`/`4` medio, `70`/`6` normal):

```bash
cat <<'EOF' > ~/ArduinoApps/diy-synth/link.conf
# Identidad de esta Arduino UNO Q en Ableton Live (Link Audio)
LINK_PEER="UNO-Q-1"
LINK_CHANNEL="DIY-Synth"

# Volumen seguro de audífonos en el UNO Media Carrier (ALSA card 0)
HPH_DIGITAL_VOL="70"
HPH_ANALOG_VOL="6"
EOF

chmod +x ~/ArduinoApps/diy-synth/start-pd.sh
```

---

## 5. Desactivar el ahorro de energía Wi-Fi (clave para Audio sobre IP)
Evita que la radio Wi-Fi duerma entre *beacons* y cause picos de latencia o pérdida de paquetes UDP:

```bash
sudo tee /etc/NetworkManager/conf.d/99-wifi-powersave-off.conf >/dev/null <<'EOF'
[connection]
wifi.powersave = 2
EOF

# Aplicar a la conexión Wi-Fi activa y al driver actual
ACTIVE_WIFI="$(nmcli -t -f NAME,TYPE connection show --active | awk -F: '$2=="802-11-wireless"{print $1; exit}')"
[ -n "$ACTIVE_WIFI" ] && sudo nmcli connection modify "$ACTIVE_WIFI" 802-11-wireless.powersave 2
sudo iw dev wlan0 set power_save off
```

---

## 6. Habilitar prioridad de audio en tiempo real (`rtprio`)
Permite que Pure Data y los procesos del grupo `audio` se ejecuten sin interrupciones de planificación de CPU:

```bash
sudo tee /etc/security/limits.d/99-audio-rt.conf >/dev/null <<'EOF'
@audio   -  rtprio     95
@audio   -  memlock    unlimited
EOF
```

---

## 7. Validar carga de `main.pd` + `void.linkaudio.send~`
Prueba en seco (sin abrir la tarjeta de audio) para confirmar cero errores antes de continuar con el **Paso 6** de [README.md](README.md):

```bash
timeout 2 pd -nogui -noaudio -stderr \
    -path ~/ArduinoApps/diy-synth/pd \
    -path ~/ArduinoApps/diy-synth/pd/externals \
    -send "; link_peer_set UNO-Q-1 ; link_channel_set DIY-Synth" \
    -open ~/ArduinoApps/diy-synth/pd/main.pd
```
