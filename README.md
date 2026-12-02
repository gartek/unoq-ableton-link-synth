# Arduino UNO Q + Media Carrier — DIY Synth con Audio sobre IP (Ableton Link Audio)

Este repositorio permite convertir una **Arduino UNO Q** con el accesorio **Arduino UNO Media Carrier** en un sintetizador y caja de ritmos (**Pure Data**) con:

1. **Salida de audio dual simultánea (48 kHz):**
   * **Local (analógica):** audífonos 3.5 mm del UNO Media Carrier (`ALSA S16_LE`).
   * **Red (Audio sobre IP / AoIP):** transmisión estéreo en tiempo real hacia **Ableton Live 12.4+** mediante **Ableton Link Audio** (`Void-LinkAudio` sobre `github.com/ableton/link`).
2. **Sincronización estricta al Ableton Live central:** el **BPM**, la **fase de compás** (paso 1 siempre clavado al beat 1) y el **Play / Stop** son controlados 100% por Ableton Live.
3. **Interfaz Web estilo Pure Data Vanilla:** accesible desde cualquier navegador en `http://<IP-DE-LA-UNO-Q>:7000` con telemetría en vivo (BPM, peers conectados, paso activo sincronizado).
4. **Identidad configurable para múltiples tarjetas:** cada Arduino UNO Q puede tener su propio nombre de **Peer** y **Canal** en Ableton Live (por ejemplo `UNO-Q-1 / Bateria`, `UNO-Q-2 / Synth`) para recibir varias tarjetas en pistas separadas de forma simultánea.

---

## Tabla de contenidos

1. [Proyectos base y créditos](#1-proyectos-base-y-créditos)
2. [Arquitectura y fundamentos de Audio sobre IP (AoIP)](#2-arquitectura-y-fundamentos-de-audio-sobre-ip-aoip)
3. [Requisitos previos (Hardware y Software)](#3-requisitos-previos-hardware-y-software)
4. [Paso 1 — Conectar la UNO Q, configurar Wi-Fi y abrir la terminal en Arduino App Lab](#4-paso-1--conectar-la-uno-q-configurar-wi-fi-y-abrir-la-terminal-en-arduino-app-lab)
5. [Paso 2 — Actualizar una tarjeta limpia o desactualizada (Debian Trixie)](#5-paso-2--actualizar-una-tarjeta-limpia-o-desactualizada-debian-trixie)
6. [Paso 3 — Revisión de volumen seguro y prueba de audífonos en el UNO Media Carrier](#6-paso-3--revisión-de-volumen-seguro-y-prueba-de-audífonos-en-el-uno-media-carrier)
7. [Paso 4 — Descargar este proyecto desde GitHub](#7-paso-4--descargar-este-proyecto-desde-github)
8. [Paso 5 — Instalar Pure Data 0.57+, Void-LinkAudio y definir el nombre en Ableton](#8-paso-5--instalar-pure-data-057-void-linkaudio-y-definir-el-nombre-en-ableton)
9. [Paso 6 — Optimizar y verificar la red Wi-Fi para Audio sobre IP](#9-paso-6--optimizar-y-verificar-la-red-wi-fi-para-audio-sobre-ip)
10. [Paso 7 — Arrancar el sintetizador y abrir la interfaz web Pure Data](#10-paso-7--arrancar-el-sintetizador-y-abrir-la-interfaz-web-pure-data)
11. [Paso 8 — Configurar Ableton Live 12.4+ (macOS y Windows)](#11-paso-8--configurar-ableton-live-124-macos-y-windows)
12. [Paso 9 — Cambiar el nombre de la tarjeta o usar varias UNO Q a la vez](#12-paso-9--cambiar-el-nombre-de-la-tarjeta-o-usar-varias-uno-q-a-la-vez)
13. [Solución de problemas comunes (Troubleshooting)](#13-solución-de-problemas-comunes-troubleshooting)
14. [Cómo subir esta carpeta a tu propio repositorio de GitHub](#14-cómo-subir-esta-carpeta-a-tu-propio-repositorio-de-github)
15. [Anexo — Alternativa avanzada sin Arduino App Lab (ADB / SSH / Wi-Fi por consola)](#15-anexo--alternativa-avanzada-sin-arduino-app-lab-adb--ssh--wi-fi-por-consola)

---

## 1. Proyectos base y créditos

Este proyecto integra y extiende los siguientes desarrollos de código abierto y documentación oficial:

| Proyecto / Tecnología | Rol en este proyecto | Referencia |
|---|---|---|
| **DIY Synth (Arduino Project Hub / `modulino-udp-pure-data`)** | Sintetizador y caja de ritmos base en Pure Data (`drum.pd`, `synth.pd`, `udp_io.pd`), puente Python (`arduino.app_bricks.web_ui` + `Bridge`) y sketch I²C para Modulinos sobre Arduino UNO Q. | [DIY Synth en Arduino Project Hub](https://projecthub.arduino.cc/Arduino_Genuino/diy-synth-a794df#section7) |
| **Arduino UNO Q & UNO Media Carrier** | Hardware dual MPU (Debian 13 ARM64) + MCU y placa de expansión de audio con códec Qualcomm (`Arduino-Imola-HPH-LOUT`). | [Manual oficial del UNO Media Carrier (Audio)](https://docs.arduino.cc/tutorials/uno-media-carrier/user-manual/#audio) |
| **Pure Data (Pd Vanilla)** | Motor DSP de audio en tiempo real creado por Miller Puckette (usamos `0.57.0+` de Debian `trixie-backports`). | [puredata.info](https://puredata.info) |
| **Ableton Link & Link Audio** | Protocolo y librería C++17 oficial de Ableton AG (licencia dual GPLv2+ / propietaria) para sincronización musical en red y transmisión de audio alineado a la grilla. | [github.com/ableton/link](https://github.com/ableton/link) |
| **Void-LinkAudio (by gluon)** | Externals open-source (GPL-2.0-or-later) para Pure Data Vanilla (`void.linkaudio.send~` y `void.linkaudio.receive~`, compilados para `linux-arm64`) construidos sobre `ableton/link`. | [github.com/gluon/Void-LinkAudio](https://github.com/gluon/Void-LinkAudio) |
| **ALSA (`alsa-utils` / `alsa-ucm-conf`) & NetworkManager** | Gestión directa del DAC `S16_LE` sin ruido, control de ganancias hardware (`amixer`/`alsaucm`) y configuración Wi-Fi de baja latencia (`iw`/`nmcli`). | Debian 13 (Trixie) |

---

## 2. Arquitectura y fundamentos de Audio sobre IP (AoIP)

### ¿Qué es Audio sobre IP (AoIP) en este proyecto?

En lugar de llevar un cable analógico desde la Arduino UNO Q hasta una interfaz de audio en el computador, **Audio sobre IP (AoIP)** digitaliza y empaqueta la señal de audio en paquetes de red (**UDP**) y los transmite por la red local (Wi-Fi o Ethernet) directamente hacia Ableton Live.

En este proyecto usamos **Ableton Link Audio** (extensión oficial de [`github.com/ableton/link`](https://github.com/ableton/link) integrada en Pure Data mediante [`Void-LinkAudio`](https://github.com/gluon/Void-LinkAudio)):

* **Descubrimiento automático (Sin servidor central):** los dispositivos en la misma subred LAN se descubren solos mediante **UDP multicast** (`224.76.78.75`, puerto `20808`). No hace falta escribir IPs en Ableton.
* **Reloj musical compartido (Ableton Link clásico):** todos los participantes comparten un reloj continuo de **tempo (BPM)**, **fase dentro del compás (*quantum*, 4 beats en 4/4)** y estado **Play/Stop (*Start Stop Sync*)**.
* **Flujo de audio alineado a la grilla (Link Audio):** Pure Data envía bloques de audio **PCM estéreo sin comprimir de 16 bits a 48 000 Hz** (~1.54 Mbps por canal estéreo). Cada paquete lleva una estampa temporal musical (`beatsAtBufferBegin`) que le permite a Ableton Live alinear el audio al *beat* exacto compensando la latencia de red.

### Diagrama de flujo del sistema

```text
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                        COMPUTADOR (macOS / Windows)                     │
  │   Ableton Live 12.4+ (Maestro de Tempo, Fase y Play/Stop + Receptor)    │
  │   Navegador Web ──▶ http://<IP-UNO-Q>:7000 (Interfaz estilo Pure Data)  │
  └──────────────────────────▲──────────────────────────┬───────────────────┘
                             │ Wi-Fi 5 GHz (LAN)        │ HTTP / WebSocket
      Link Audio (UDP PCM)   │ + Link Multicast :20808  │ :7000
                             │                          ▼
  ┌──────────────────────────┴──────────────────────────────────────────────┐
  │                       ARDUINO UNO Q (Debian Linux)                      │
  │                                                                         │
  │  ┌──────────────────────────────┐   UDP :7400 (comandos)                │
  │  │ Docker: python/main.py       │──────────────────────┐                │
  │  │ FastAPI + WebUI (ui/index)   │◀─────────────────────┤                │
  │  └──────────────────────────────┘   UDP :7401 (estado) │                │
  │                                                        ▼                │
  │  ┌────────────────────────────────────────────────────────────────────┐ │
  │  │ Host: Pure Data 0.57+ (pd/main.pd @ 48000 Hz)                      │ │
  │  │                                                                    │ │
  │  │  [void.linkaudio.send~] (dentro de [pd link_send] con [block~ 512])│ │
  │  │      │ tempo~, phase~, transport~                                  │ │
  │  │      ▼                                                             │ │
  │  │  [pd/transport.pd] ──▶ [pd/drum.pd] + [pd/synth.pd]                │ │
  │  │                                │                                   │ │
  │  │                                ▼                                   │ │
  │  │                          [pd master]                               │ │
  │  │                           ├──▶ [dac~] ──▶ ALSA S16_LE (plughw:0,0) │ │
  │  │                           │               Audífonos 3.5 mm         │ │
  │  │                           └──▶ [void.linkaudio.send~] ──▶ Red IP   │ │
  │  └────────────────────────────────────────────────────────────────────┘ │
  └─────────────────────────────────────────────────────────────────────────┘
```

### Resultados de experimentación

Durante las pruebas de integración realizadas en la **Arduino UNO Q** (Debian 13 `arm64`, códec `Arduino-Imola-HPH-LOUT`, driver Wi-Fi `ath10k_snoc`) junto con **Ableton Live 12.4.5**, se registraron los siguientes hallazgos que definen la configuración base de este repositorio:

| Parámetro evaluado | Comportamiento observado en pruebas | Configuración validada |
|---|---|---|
| **Frecuencia de muestreo** | `void.linkaudio.send~` no realiza *resampling* interno; operar Pure Data y Ableton Live a tasas distintas genera desbordamientos de buffer y cortes continuos. | **`48 000 Hz`** fijos en Pure Data (`-r 48000`) y en Ableton Live. |
| **Tamaño de bloque Link Audio** | Con `period_size = 480` (`10 ms`) en ALSA y el bloque por defecto de Pd (`64` muestras / `1.33 ms`), el envío se agrupaba en ráfagas de 7–8 bloques en `< 0.2 ms` seguidas de `~9 ms` sin transmisión. El audio local en audífonos era continuo, pero en Ableton Live presentaba cortes y silencios. | Encapsulado de `void.linkaudio.send~` en `[pd link_send]` con **`[block~ 512]`** (`10.67 ms`, `~93.75 pkt/s`), manteniendo `64` muestras en el secuenciador y el sintetizador. |
| **Backend de audio local (audífonos)** | Al enrutar Pure Data mediante PipeWire (`pw-jack`), el códec del Media Carrier se abría en formato `S24_LE` (`MMAP_INTERLEAVED`), produciendo ruido digital en los audífonos. | Salida local directa por **ALSA (`pd -alsa`, `plughw:0,0`)** en formato **`S16_LE` (`RW_INTERLEAVED`)**, con señal limpia en audífonos. |
| **Enlace inalámbrico Wi-Fi** | Con ahorro de energía por defecto y asociación a un nodo con `52%` de señal se midió **`20%` de pérdida de paquetes** y picos de latencia de hasta **`318 ms`**, provocando pérdida de señal en Ableton Live. | Conexión en banda **5 GHz** con señal alta (`97%`) y **`wifi.powersave = 2`** (desactivado): pérdida reducida a **`0%`** y recepción continua en Ableton Live. |

---

## 3. Requisitos previos (Hardware y Software)

### Hardware
* **Arduino UNO Q** + **Arduino UNO Media Carrier** acoplado.
* **Cable USB-C** de datos (para conectar la UNO Q al computador).
* **Audífonos con conector 3.5 mm** conectados al puerto **MIC-IN / Headphones Out** del Media Carrier.
* **Router Wi-Fi (recomendado 5 GHz)** al que se conectarán **tanto el computador como la(s) Arduino UNO Q** en la misma red local (sin aislamiento de clientes / *AP Isolation* desactivado).

### Software en el computador (macOS o Windows)
* **Ableton Live 12.4 o superior** (Link Audio se introdujo en Live 12.4).
* **Arduino App Lab** (disponible para macOS y Windows: permite conectar la placa al Wi-Fi, abrir su terminal Linux integrada y ejecutar la aplicación web sin instalar herramientas adicionales como `adb` o `ssh`).

---

## 4. Paso 1 — Conectar la UNO Q, configurar Wi-Fi y abrir la terminal en Arduino App Lab

**Para qué sirve este paso:** dejar la Arduino UNO Q conectada a la **misma red Wi-Fi** que tu computador (para descargar paquetes y transmitir Audio sobre IP hacia Ableton Live) y abrir su terminal Linux desde **Arduino App Lab**. Este proceso es **idéntico en macOS y Windows**.

1. Conecta la **Arduino UNO Q** a tu computador mediante un cable **USB-C de datos**.
2. Abre **Arduino App Lab** y espera a que reconozca tu placa en la barra inferior.
3. **Conecta la placa al Wi-Fi desde Arduino App Lab:**
   * Si es una tarjeta limpia, completa el asistente inicial de configuración (nombre de la placa, contraseña del usuario `arduino` y conexión Wi-Fi).
   * Si ya estaba configurada, abre el panel de **red / Wi-Fi** en Arduino App Lab y conéctala a la **misma red Wi-Fi** que usa tu computador con Ableton Live *(preferiblemente en banda **5 GHz** para menor latencia)*.
4. **Abre la terminal integrada de la UNO Q:**
   * Haz clic en el **icono de terminal (*Connect to the board's shell*)** junto al nombre de tu placa en la barra de estado inferior de Arduino App Lab.
   * Se abrirá una consola Linux conectada como usuario `arduino`.
5. **Comprueba la dirección IP asignada** (la necesitarás luego para abrir la interfaz web):
   ```bash
   ip -4 addr show wlan0
   ```
   Anota la dirección que aparece después de `inet` (por ejemplo `192.168.3.8`).

> **Nota:** Si la placa es nueva y pide contraseña al ejecutar `sudo`, usa la que elegiste en el asistente inicial de Arduino App Lab (o `arduino` si aún no se cambió). Si prefieres no usar Arduino App Lab y conectarte con `adb` o `ssh`, consulta el [Anexo al final de esta guía](#15-anexo--alternativa-avanzada-sin-arduino-app-lab-adb--ssh--wi-fi-por-consola).

---

## 5. Paso 2 — Actualizar una tarjeta limpia o desactualizada (Debian Trixie)

**Para qué sirve este paso:** una tarjeta nueva o guardada puede traer paquetes desactualizados. Además, Pure Data en Debian 13 estable es `0.55.2`, pero **`Void-LinkAudio` requiere Pure Data `0.56-2` o superior**; por eso verificamos que el repositorio oficial **`trixie-backports`** (que incluye **Pure Data `0.57.0+`**) esté habilitado.
 
Ejecuta estos comandos **en la terminal de Arduino App Lab**:

```bash
# 1. Comprobar si trixie-backports ya existe; si no aparece nada, se habilita automáticamente
grep -r "trixie-backports" /etc/apt/sources.list /etc/apt/sources.list.d/ || \
sudo tee /etc/apt/sources.list.d/debian-backports.sources >/dev/null <<'EOF'
Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie-backports
Components: main contrib non-free non-free-firmware
Enabled: yes
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF

# 2. Actualizar índices y paquetes base del sistema operativo
sudo apt-get update
sudo apt-get upgrade -y
```

---

## 6. Paso 3 — Revisión de volumen seguro y prueba de audífonos en el UNO Media Carrier

**Para qué sirve este paso:** confirmar que los audífonos y el códec de audio de la Media Carrier funcionan correctamente a nivel de hardware **y bajar el volumen ANTES de reproducir audio**, protegiendo tus oídos.

> **ADVERTENCIA DE SEGURIDAD AUDITIVA:** Una Arduino UNO Q recién configurada puede traer de fábrica el volumen digital en **`84` (`0 dB`)** e incluso un canal amplificado a **`101` (`+17 dB`)** y la etapa analógica en **`10/20`**, lo que hace que `speaker-test` suene **extremadamente fuerte y desbalanceado** en audífonos. **Revisa y baja estos controles ANTES de ponerte los audífonos.**

Conecta tus audífonos al puerto **MIC-IN / Headphones Out (TRRS 3.5 mm)** (sin ponértelos todavía) y ejecuta en la terminal de la UNO Q:

### 3.1 Instalar herramientas ALSA e inspeccionar los niveles actuales
```bash
# Instalar herramientas de audio ALSA (aplay, amixer, speaker-test, alsaucm)
sudo apt-get install -y alsa-utils

# Verificar que aparece la tarjeta Arduino-Imola-HPH-LOUT (card 0)
aplay -l

# Inspeccionar los volúmenes actuales del códec antes de reproducir nada
for c in "RX_RX0 Digital Volume" "RX_RX1 Digital Volume" "HPHL Volume" "HPHR Volume"; do
  amixer -c 0 cget name="$c" | grep -E "name=|values=|dBscale"
done
```

### 3.2 Entender la escala de volumen del códec Qualcomm (UNO Media Carrier)
* **`RX_RX0 Digital Volume` (izq.) y `RX_RX1 Digital Volume` (der.):** rango `0` a `124` (paso `1 dB`), donde **`84 = 0 dB`**. Cualquier valor por encima de `84` amplifica y puede distorsionar.
* **`HPHL Volume` / `HPHR Volume` (etapa analógica de audífonos):** rango `0` a `20`.

| Nivel recomendado | `RX_RX0` / `RX_RX1 Digital` | `HPHL` / `HPHR` | Uso recomendado |
|---|---|---|---|
| **Muy suave (seguro para primera prueba)** | **`45`** (`-39 dB`) | **`2`** | Primera prueba con `speaker-test` o audífonos sensibles (IEMs) |
| **Medio** | **`60`** (`-24 dB`) | **`4`** | Uso moderado en estudio |
| **Normal (`diy-synth` por defecto)** | **`70`** (`-14 dB`) | **`6`** | Balanceado con `master_vol = 0.45` dentro de Pure Data |

### 3.3 Fijar un volumen suave, probar y guardar el ajuste
```bash
# 1. Enrutar UCM a audífonos y bajar ambos canales a un nivel suave y equilibrado
alsaucm -c "Arduino-Imola-HPH-LOUT" set _verb Headphones set _enadev Headphones
amixer -c 0 sset 'RX_RX0 Digital' 45
amixer -c 0 sset 'RX_RX1 Digital' 45
amixer -c 0 sset 'HPHL' 2 unmute
amixer -c 0 sset 'HPHR' 2 unmute

# 2. Probar audio estéreo ("Front Left" / "Front Right")
speaker-test -D plughw:0,0 -c 2 -t wav -l 1

# 3. Guardar el volumen en ALSA para que persista tras reiniciar
sudo alsactl store
```
> **Importante para `diy-synth`:** cuando lanzas `./start-pd.sh`, el script aplica los valores `HPH_DIGITAL_VOL` y `HPH_ANALOG_VOL` definidos en **`link.conf`** (por defecto `70` y `6`). Si prefieres que tus audífonos suenen siempre más suaves (por ejemplo `45` y `2`, o `60` y `4`), simplemente edita esas dos líneas en `link.conf` después del Paso 5.

---

## 7. Paso 4 — Descargar este proyecto desde GitHub

**Para qué sirve este paso:** copiar el proyecto completo (`pd/`, `python/`, `ui/`, `sketch/`, `start-pd.sh`, `install-unoq.sh`) en `/home/arduino/ArduinoApps/diy-synth`, que es la carpeta donde Arduino App Lab detecta y ejecuta las aplicaciones de la UNO Q.

> **Importante:** Reemplaza `<TU-USUARIO>/<TU-REPO>` por la URL real del repositorio donde subiste esta carpeta en GitHub.

En la terminal de **Arduino App Lab**:
```bash
sudo apt-get install -y git
mkdir -p ~/ArduinoApps
cd ~/ArduinoApps

# Clona el repositorio como 'diy-synth'
git clone https://github.com/<TU-USUARIO>/<TU-REPO>.git diy-synth
cd diy-synth
```

*(Si necesitas copiar archivos desde tu computador sin usar Wi-Fi, revisa el [Anexo](#15-anexo--alternativa-avanzada-sin-arduino-app-lab-adb--ssh--wi-fi-por-consola).)*

---

## 8. Paso 5 — Instalar Pure Data 0.57+, Void-LinkAudio y definir el nombre en Ableton

Aquí es donde defines **el nombre exacto con el que verás esta tarjeta en Ableton Live** (por ejemplo `--peer UNO-Q-2 --channel Percusion`).

En la terminal de **Arduino App Lab**:
```bash
cd ~/ArduinoApps/diy-synth
chmod +x install-unoq.sh start-pd.sh

# Cambia "UNO-Q-1" y "DIY-Synth" por el nombre que quieras ver en Ableton Live (sin espacios)
./install-unoq.sh --peer UNO-Q-1 --channel DIY-Synth
```

**Qué hace automáticamente `install-unoq.sh`:**
1. Verifica/habilita `trixie-backports`.
2. Instala **Pure Data `0.57.0+`** junto con `alsa-utils`, `iw`, `curl` y `unzip`.
3. Descarga los binarios `linux-arm64` de **`VoidLinkAudio-Pd v0.3.0`** (`void.linkaudio.send~.pd_linux` y `void.linkaudio.receive~.pd_linux`) y los copia en `pd/externals/` y `~/Documents/Pd/externals/VoidLinkAudio/`.
4. Guarda tu nombre personalizado (`LINK_PEER`, `LINK_CHANNEL`) y volumen seguro (`HPH_DIGITAL_VOL`, `HPH_ANALOG_VOL`) en `link.conf`.
5. Desactiva el ahorro de energía Wi-Fi (`wifi.powersave = 2`) y habilita prioridad de audio en tiempo real (`@audio rtprio 95`).
6. Valida que `pd/main.pd` y `void.linkaudio.send~` carguen sin errores.

> Si prefieres ejecutar cada paso manualmente en lugar de usar el script, consulta [INSTALACION_MANUAL.md](INSTALACION_MANUAL.md).

---

## 9. Paso 6 — Optimizar y verificar la red Wi-Fi para Audio sobre IP

**Para qué sirve este paso:** en Audio sobre IP, una señal débil o el ahorro de energía Wi-Fi causan cortes y silencios en Ableton aunque los audífonos locales suenen perfecto.

### 6.1 Verificar que la UNO Q esté en 5 GHz con señal fuerte y sin `power_save`
En la terminal de la UNO Q:
```bash
# Ver a qué punto de acceso (BSSID) y frecuencia está conectada (busca > 5000 MHz y SIGNAL >= 80)
nmcli -f IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,BARS dev wifi list

# Verificar que Power Save está en 'off'
sudo iw dev wlan0 get power_save
```
Si `wlan0` quedó conectada a un nodo lejano (ej. señal 50%) o en 2.4 GHz habiendo un AP 5 GHz cercano con señal >90%, fíjala a ese BSSID y banda `a` (5 GHz):
```bash
# Reemplaza "NOMBRE_WIFI" y "AA:BB:CC:DD:EE:FF" por el BSSID 5 GHz con mejor señal
sudo nmcli con mod "NOMBRE_WIFI" 802-11-wireless.powersave 2
sudo nmcli con mod "NOMBRE_WIFI" 802-11-wireless.band a
sudo nmcli con mod "NOMBRE_WIFI" 802-11-wireless.bssid AA:BB:CC:DD:EE:FF
sudo nmcli con up "NOMBRE_WIFI"
```

### 6.2 Medir pérdida de paquetes y latencia desde tu computador
Anota la IP de la UNO Q (`ip -4 addr show wlan0`) y haz una prueba rápida de red:

* **macOS (Terminal):**
  ```bash
  ping -c 30 -i 0.05 <IP-DE-TU-UNO-Q>
  ```
* **Windows (PowerShell):**
  ```powershell
  ping -n 30 <IP-DE-TU-UNO-Q>
  ```
**Resultado esperado para AoIP estable:** **`0%` de pérdida de paquetes** y latencia promedio baja (idealmente `< 15–30 ms`). Si ves pérdida de paquetes (`> 1%`), acerca la placa al router o conéctala a la banda 5 GHz.

---

## 10. Paso 7 — Arrancar el sintetizador y abrir la interfaz web Pure Data

> **Nota sobre el arranque:** Este proyecto **NO se autoejecuta al encender la Arduino UNO Q**. Tanto al terminar la instalación como cada vez que reinicies la placa, debes lanzar manualmente las dos piezas que lo componen.

El proyecto tiene **dos piezas que trabajan juntas**:
1. **App Web / Docker (`python/main.py` + `ui/index.html`):** publica la interfaz web estilo Pure Data en el puerto **`7000`** y envía controles por UDP al puerto **`7400`** (recibiendo telemetría en vivo en el puerto **`7401`**).
2. **Motor de audio en el host (`start-pd.sh` → `pd/main.pd`):** corre Pure Data con acceso directo al hardware ALSA (`plughw:0,0`) y a la red Wi-Fi (`void.linkaudio.send~`).

### 7.1 Iniciar la App Web (Docker)
* **Desde Arduino App Lab (macOS/Windows):** selecciona el proyecto **`DIY Synth`** y pulsa **Run**.
* **O desde la terminal de la UNO Q:**
  ```bash
  arduino-app-cli app start ~/ArduinoApps/diy-synth
  ```
  *(La primera vez tarda un poco mientras prepara el contenedor; puedes verificar que esté corriendo con `arduino-app-cli app ps`.)*

### 7.2 Iniciar el motor de audio Pure Data
En la terminal de **Arduino App Lab** (o haciendo doble clic en `start-pd.desktop` si usas monitor/escritorio):
```bash
# Arranca usando los nombres y volumen definidos en link.conf
nohup ~/ArduinoApps/diy-synth/start-pd.sh > /tmp/diy-synth-pd.log 2>&1 < /dev/null &

# Comprobar que arrancó sin errores y en formato ALSA S16_LE
sleep 2
cat /tmp/diy-synth-pd.log
cat /proc/asound/card0/pcm0p/sub0/hw_params
```
Deberías ver `format: S16_LE` y `rate: 48000` sin mensajes de error.

### 7.3 Abrir la interfaz estilo Pure Data
Abre en tu navegador (en macOS, Windows o celular en la misma red Wi-Fi):
```text
http://<IP-DE-TU-UNO-Q>:7000
```
* Pulsa **`test_audio`** para confirmar que suena el arpegio de prueba en los audífonos.
* Verás el indicador **`LINK: waiting Ableton…`** hasta que actives Link en Ableton Live.

### 7.4 Cómo detenerlo (o volver a lanzarlo tras reiniciar la placa)
Para detener ambas piezas limpiamente en la terminal de la UNO Q:
```bash
pkill -x pd
arduino-app-cli app stop ~/ArduinoApps/diy-synth
```
Para volver a iniciarlo después de reiniciar la UNO Q, solo repite estos dos comandos en la terminal de la UNO Q (o pulsa **Run** en Arduino App Lab y luego ejecuta `start-pd.sh`):
```bash
arduino-app-cli app start ~/ArduinoApps/diy-synth
nohup ~/ArduinoApps/diy-synth/start-pd.sh > /tmp/diy-synth-pd.log 2>&1 < /dev/null &
```

---

## 11. Paso 8 — Configurar Ableton Live 12.4+ (macOS y Windows)

1. **Verifica la frecuencia de muestreo en Ableton Live:**
   * Ve a **Settings / Preferences → Audio** y confirma que **Sample Rate** esté en **`48000`** (crítico para evitar cortes en Link Audio).
2. **Activa Ableton Link y Link Audio:**
   * Ve a **Settings / Preferences → Link, Tempo & MIDI** y activa:
     * **Show Link Toggle:** `ON`
     * **Start Stop Sync:** `ON` (permite que Play/Stop de Ableton arranque y detenga el secuenciador de la UNO Q)
     * **Link Audio:** `ON`
3. **Activa el botón `Link`** en la esquina superior izquierda de Ableton Live:
   * Aparecerá **`1 Link`** (o `N Link` si conectas varias tarjetas).
   * En la interfaz web (`http://<IP-UNO-Q>:7000`) verás cambiar el estado a **`LINK: 1 peer`** mostrando el **BPM real** de Ableton Live.
4. **Recibe el audio en una pista de Ableton Live:**
   * Crea una **pista de Audio** (si no ves las opciones de entrada/salida, activa el botón **`I-O`** en el borde derecho de Ableton).
   * En **Audio From** (primer menú desplegable), selecciona **`Link Audio`**.
   * En el menú inferior, selecciona **`<TU-PEER> / <TU-CANAL>`** (por ejemplo **`UNO-Q-1 / DIY-Synth`**).
   * Cambia **Monitor** de `Auto` a **`In`**.
5. **Prueba en vivo:**
   * Pulsa **Play (Espacio)** en Ableton Live: el patrón del Drum Machine arrancará clavado al beat 1, sonando a la vez por los audífonos de la UNO Q y entrando en la pista de Ableton Live.
   * Cambia el **BPM** en Ableton Live y detén/reanuda con **Espacio**: la UNO Q seguirá el tempo y el transporte al instante.

> **Nota para Windows:** La primera vez que actives Link / Link Audio en Windows, **Windows Defender Firewall** te preguntará si deseas permitir el acceso de Ableton Live en redes privadas. Marca **Redes privadas** y haz clic en **Permitir acceso**.

---

## 12. Paso 9 — Cambiar el nombre de la tarjeta o usar varias UNO Q a la vez

Puedes conectar **2, 3 o más Arduino UNO Q** al mismo Ableton Live central. Solo asegúrate de darle a cada tarjeta un nombre único:

### Forma 1 — Permanente (editando `link.conf`)
En la terminal de la tarjeta 2:
```bash
cat <<'EOF' > ~/ArduinoApps/diy-synth/link.conf
LINK_PEER="UNO-Q-2"
LINK_CHANNEL="Percusion"
EOF

# Reinicia Pure Data y el contenedor web para reflejar el nuevo nombre
nohup ~/ArduinoApps/diy-synth/start-pd.sh > /tmp/diy-synth-pd.log 2>&1 < /dev/null &
docker restart diy-synth-main-1
```

### Forma 2 — Temporal por línea de comandos
```bash
nohup ~/ArduinoApps/diy-synth/start-pd.sh --peer UNO-Q-3 --channel Lead > /tmp/diy-synth-pd.log 2>&1 < /dev/null &
```

En Ableton Live, simplemente crea **una pista de Audio por cada Arduino UNO Q**, elige su canal respectivo en **Audio From → Link Audio** y pon **Monitor: In** en cada una. Todas quedarán sincronizadas al mismo BPM y compás.

---

## 13. Solución de problemas comunes (Troubleshooting)

| Síntoma | Causa más probable | Solución |
|---|---|---|
| **Suena bien en audífonos, pero entrecortado o con silencios en Ableton** | 1) Pérdida de paquetes o `power_save` en Wi-Fi.<br>2) Ableton Live no está en `48000 Hz`.<br>3) Falta `[block~ 512]` en `pd/main.pd`. | 1) Ejecuta `sudo iw dev wlan0 set power_save off` y conéctate a 5 GHz con señal >80% (`ping` con 0% pérdida).<br>2) Pon Ableton Live en **48000 Hz**.<br>3) Usa el `pd/main.pd` de este repositorio (ya incluye `[block~ 512]`). |
| **Ruido digital / estática en los audífonos** | PipeWire abrió el códec Qualcomm en `S24_LE` en lugar de `S16_LE`. | Usa `start-pd.sh` en modo por defecto (`ALSA` directo sobre `plughw:0,0`) y confirma `format: S16_LE` en `/proc/asound/card0/pcm0p/sub0/hw_params`. |
| **`ALSA output error: Device or resource busy`** | PipeWire todavía mantiene ocupado `hw:0,0` por unos segundos. | Espera 6 segundos (`start-pd.sh` ya espera automáticamente hasta 6 s) o cierra cualquier app que esté reproduciendo audio antes de lanzar `start-pd.sh`. |
| **Ableton Live no ve la UNO Q (`0 peers`)** | 1) Están en redes/VLANs distintas o el router tiene *AP Isolation*.<br>2) Firewall bloqueando UDP multicast `224.76.78.75:20808`. | 1) Verifica que ambos tengan IPs en la misma subred (ej. `192.168.3.x`) y haz `ping`.<br>2) **Windows:** permite Ableton Live en redes privadas en Windows Defender Firewall. **macOS:** *Ajustes del Sistema → Red → Firewall* y *Privacidad y Seguridad → Red local → Ableton Live (ON)*. |
| **Aparece `1 Link` en Ableton, pero el Drum Machine no arranca al dar Play** | *Start Stop Sync* está desactivado en Ableton Live. | Activa **Start Stop Sync** en *Settings → Link, Tempo & MIDI* de Ableton Live. |
| **No entra sonido en la pista de Ableton aunque la UNO Q está en Play** | La pista de Audio tiene *Monitor* en `Auto` o `Off`, o no seleccionó el canal Link Audio. | Pon **Audio From → Link Audio → `<TuPeer> / <TuCanal>`** y **Monitor → `In`**. |
| **`void.linkaudio.send~: couldn't create`** | Pure Data es `< 0.56-2` o falta `-path .../pd/externals`. | Confirma `pd -version` (`>= 0.57.0`) y vuelve a correr `./install-unoq.sh`. |

---

## 14. Cómo subir esta carpeta a tu propio repositorio de GitHub

Cuando quieras publicar esta carpeta (`unoq-ableton-link-synth/`) en GitHub para descargarla en cualquier otra UNO Q:

1. Crea un repositorio vacío en [github.com/new](https://github.com/new) (por ejemplo `unoq-ableton-link-synth`, sin inicializar README ni `.gitignore`).
2. En tu computador (Terminal en macOS o PowerShell en Windows), entra a esta carpeta y ejecuta:

```bash
cd "unoq-ableton-link-synth"
git init
git add .
git commit -m "Initial commit: Arduino UNO Q DIY Synth with Ableton Link Audio"
git branch -M main
git remote add origin https://github.com/<TU-USUARIO>/unoq-ableton-link-synth.git
git push -u origin main
```

3. *(Opcional)* Actualiza `<TU-USUARIO>/<TU-REPO>` en el Paso 4 de este `README.md` con tu URL real y haz `git push`.

---

## 15. Anexo — Alternativa avanzada sin Arduino App Lab (ADB / SSH / Wi-Fi por consola)

Si en algún momento deseas configurar o administrar una Arduino UNO Q **sin abrir Arduino App Lab** (por ejemplo desde tu propia Terminal/PowerShell o para automatizar varias tarjetas):

### A.1 Abrir la terminal por USB-C usando ADB
* **macOS (Terminal):**
  ```bash
  brew install android-platform-tools
  adb devices
  adb shell
  ```
* **Windows (PowerShell):**
  ```powershell
  winget install Google.PlatformTools
  # Cierra y vuelve a abrir PowerShell, luego ejecuta:
  adb devices
  adb shell
  ```
  *(Si `winget` no está disponible, descarga **SDK Platform-Tools for Windows** desde [developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools), descomprime el ZIP y ejecuta `.\adb.exe shell`.)*

### A.2 Abrir la terminal por red Wi-Fi usando SSH
Una vez que la placa tenga IP en tu red local:
```bash
ssh arduino@<IP-DE-TU-UNO-Q>
```

### A.3 Conectar la UNO Q al Wi-Fi desde consola (`nmcli`)
Dentro de la terminal de la placa:
```bash
nmcli -f SSID,BSSID,CHAN,FREQ,SIGNAL,BARS dev wifi list
sudo nmcli dev wifi connect "NOMBRE_DE_TU_WIFI" password "CONTRASEÑA_WIFI"
ip -4 addr show wlan0
```

### A.4 Copiar el proyecto desde el computador por USB-C (`adb push`)
* **macOS (Terminal):**
  ```bash
  git clone https://github.com/<TU-USUARIO>/<TU-REPO>.git unoq-ableton-link-synth
  adb shell "mkdir -p /home/arduino/ArduinoApps/diy-synth"
  adb push unoq-ableton-link-synth/. /home/arduino/ArduinoApps/diy-synth/
  ```
* **Windows (PowerShell):**
  ```powershell
  git clone https://github.com/<TU-USUARIO>/<TU-REPO>.git unoq-ableton-link-synth
  adb shell "mkdir -p /home/arduino/ArduinoApps/diy-synth"
  adb push unoq-ableton-link-synth\. /home/arduino/ArduinoApps/diy-synth/
  ```
