# INKI v4 — Robot inteligente: cómo actualizarlo

Con esta versión INKI ya no es solo control remoto. Ahora puede:

- **Explorar solo**: camina, ve un obstáculo, se detiene, **mira a la izquierda y a la derecha** y se va por el lado con más espacio. Si se traba (rozando una esquina, por ejemplo), se da cuenta, retrocede y gira.
- **Saludar**: cuando el PIR detecta a alguien, dice "¡Hola! Soy INKI…", se contonea y prende la luz.
- **Modo guardia**: se queda quieto vigilando y saluda a quien llega.
- **Bailar** y **hablar**: desde el celular escribes una frase y INKI la dice en voz alta.
- **Cara nueva**: 10 expresiones (feliz, curioso, alerta, pensando, saludo con manito, baile con notas…), mira a su alrededor, mueve la boca al hablar y muestra **subtítulos** de lo que dice (sirve para personas sordas).

**La ESP32 NO se toca.** El cerebro corre en la Lenovo y manda las mismas órdenes que ya usaba la web (`motor:adelante`, `luz:on`…).

```
 ESP32 (sin cambios) ──USB──► Lenovo: puente.py + cerebro.py ──► broker EMQX ◄── web Vercel (celular + carita)
   sensores, motores           decide, habla (espeak-ng)                        modos, acciones, "decir"
   freno propio a 15 cm
```

Son 3 partes: **1) la web**, **2) EMQX (solo si pusieron reglas)** y **3) la Lenovo**.
Puedes hacerlas en cualquier orden: la web nueva funciona también con el puente antiguo (los botones de modos salen apagados hasta que actualices la Lenovo).

---

## 1. Subir la web nueva a Vercel

Vercel se actualiza solo cada vez que subes cambios a GitHub.

1. Abre la carpeta de tu proyecto en la PC (la que está conectada al repo de GitHub).
2. Copia **encima** los archivos de la carpeta `web/` de este ZIP. Los que cambiaron son:
   - `web/app/Cara.tsx`
   - `web/app/page.tsx`
   - `web/app/cara/page.tsx`
   - `web/app/globals.css`
   - `web/lib/useRobot.ts`
   - `web/lib/textos.ts`
   - `web/simulador-esp32.mjs`
3. En la terminal, dentro del proyecto:
   ```bash
   git add .
   git commit -m "INKI v4: cerebro, cara nueva y hablar"
   git push
   ```
4. Entra a vercel.com → tu proyecto → *Deployments*. En 1–2 minutos aparece **Ready**.

No hay variables nuevas: se usan las mismas de antes (`NEXT_PUBLIC_MQTT_URL`, `_USER`, `_PASS`).

> Ojo: si tu repo es **público**, revisa que no tenga ningún `config.env` o `.env.local` con claves. Las claves van solo en *Vercel → Settings → Environment Variables*.

---

## 2. EMQX (solo si crearon reglas de permisos)

Hay 3 órdenes nuevas y 4 estados nuevos:

| Topic | Quién publica | Qué es |
|---|---|---|
| `robot/control/modo` | web | `manual` / `explorar` / `guardia` |
| `robot/control/accion` | web | `saludar` / `bailar` |
| `robot/control/decir` | web | texto que INKI dirá |
| `robot/estado/modo` | robot | modo actual |
| `robot/estado/pensamiento` | robot | lo que está pensando ("Miro a la izquierda…") |
| `robot/estado/expresion` | robot | cara: `feliz`, `curioso`, `alerta`, `saludo`, `baile`… |
| `robot/estado/habla` | robot | lo que está diciendo (subtítulos) |

- Si **no** pusieron reglas (*Access Control → Authorization*), no hay que hacer nada.
- Si las pusieron por usuario: el usuario **web** debe poder publicar en `robot/control/#` y el usuario **robot** en `robot/estado/#`. La regla del usuario `inki_api` (app Flutter) no necesita cambios.

---

## 3. Actualizar la Lenovo

En la Lenovo, la carpeta del robot es la de siempre (en la prueba del lab fue `~/Descargas/robot-iot`). **No borres tu `config.env`**: tiene tus claves.

1. Pasa a la Lenovo (USB o descarga) estos archivos de la carpeta `lenovo/` del ZIP:
   `puente.py`, `cerebro.py`, `esp32_simulada.py`, `requirements.txt`, `instalar.sh`.
2. Detén el puente y cópialos encima:
   ```bash
   sudo systemctl stop robot-puente
   cd ~/Descargas/robot-iot          # tu carpeta
   cp ~/Descargas/INKI_v4/lenovo/{puente.py,cerebro.py,esp32_simulada.py,requirements.txt,instalar.sh} lenovo/
   ```
3. Vuelve a correr el instalador (necesita internet). Instala la voz `espeak-ng` y deja el servicio listo para que la voz salga por los parlantes:
   ```bash
   sudo bash lenovo/instalar.sh
   ```
4. Prueba la voz:
   ```bash
   espeak-ng -v es-419 "Hola, soy INKI"
   ```
5. Mira que todo arranque:
   ```bash
   journalctl -u robot-puente -f
   ```
   Debe salir `Cerebro listo. Modo: manual` y `ESP32 EN LÍNEA`. En la web, la pastilla **Cerebro** se pone verde.

**Opcional:** al final de `lenovo/config.env.example` están los ajustes del cerebro (`GIRO_90_S`, `OBSTACULO_CM`, voz…). Copia los que quieras cambiar a tu `config.env` y reinicia con `sudo systemctl restart robot-puente`.

**Si usaban `puente_seguro.py` (API Flask del lab 12):** el puente nuevo ya incluye esa telemetría HTTP. Pon `INKI_HTTP_URL` e `INKI_DEVICE_TOKEN` en `config.env` y usa solo `puente.py` (nunca los dos a la vez: se pelean por el USB).

---

## 4. Primera prueba (con cuidado)

1. **Ruedas en el aire** (robot sobre una caja). En la web elige **Explorar**: deberías ver que gira y "mira" cuando le pones la mano delante del sensor.
2. Prueba que **STOP** y cualquier flecha lo devuelven a **Manual** al instante.
3. Ahora en el **piso**, en un espacio abierto, con el celular en la mano.

### Calibrar el giro (importante)

El cerebro calcula los giros por tiempo (`GIRO_90_S`, por defecto 0.6 s = 90°). Cada robot gira a distinta velocidad.

- Pulsa **Bailar**: el último paso del baile es **una vuelta completa** (4 × `GIRO_90_S`).
- Si da **más** de una vuelta → baja el número (ej. `0.5`). Si da **menos** → súbelo (ej. `0.75`).
- Cámbialo en `config.env` y `sudo systemctl restart robot-puente`.

### Si se asusta mucho o muy poco

- `OBSTACULO_CM=45`: a qué distancia empieza a esquivar. Más alto = más prudente.
- `PASO_S` / `PAUSA_S`: explora a pasitos (más lento y seguro). Con `PAUSA_S=0` avanza seguido.

---

## 5. Probar el cerebro sin el robot

En cualquier Linux (o en la misma Lenovo con el robot desconectado):

```bash
# Terminal 1: una ESP32 falsa dentro de una habitación virtual
python3 lenovo/esp32_simulada.py          # imprime algo como /dev/pts/3

# Terminal 2: el puente usando ese puerto falso
sudo systemctl stop robot-puente
SERIAL_PORT=/dev/pts/3 lenovo/.venv/bin/python lenovo/puente.py
```

Abre la web, elige **Explorar** y verás en la carita cómo piensa y esquiva. Cada 35 s aparece una "persona" en el PIR para probar el saludo. En `docs/recorrido_simulado.png` está el camino que hizo INKI en 3 minutos dentro de esa habitación.

---

## 6. Seguridad (léelo)

- Arranca **siempre** en modo manual. Tocar cualquier flecha o STOP → manual al instante.
- Si no llegan datos de la ESP32 por más de 1.5 s, el cerebro se detiene.
- Explorar dura máximo 5 minutos (`EXPLORAR_MAX_S`) y luego pasa solo a guardia.
- Si cierras el programa (Ctrl+C o `systemctl stop`), primero manda `motor:parar`.
- El puente ya no ejecuta órdenes **viejas** guardadas en el broker (mensajes *retained*).
- La ESP32 mantiene su freno propio a 15 cm.
- **Límite real:** el HC-SR04 solo ve hacia adelante y atrás, en un cono angosto. Puede no ver patas de sillas, cables o esquinas de lado. El cerebro detecta cuando se traba, pero úsalo siempre con alguien cerca.

---

## 7. Cómo explicarlo al profesor

- **Capa de percepción:** HC-SR04 ×2 y PIR en la ESP32.
- **Capa de red:** ESP32 → USB → Lenovo → MQTT con TLS (8883) → EMQX Cloud ← WebSocket seguro (8084) ← web.
- **Procesamiento en el borde (edge computing):** el cerebro corre **en la Lenovo**, no en la nube. Por eso explora y esquiva **aunque se caiga el internet**: decide en 100 ms sin esperar al broker.
- **Capa de aplicación:** web en Vercel (control + carita) y app Flutter.
- **Máquina de estados:** modos manual / explorar / guardia; rutinas esquivar, saludar, bailar, detectar atasco.
- **Demo en MQTTX:** suscríbete a `robot/#` y publica `explorar` en `robot/control/modo`. Vas a ver llegar `robot/estado/pensamiento` con cada decisión.

---

## Si algo falla

| Qué pasa | Qué revisar |
|---|---|
| Pastilla **Cerebro** gris | La Lenovo sigue con el puente viejo: repite el paso 3. |
| No se escucha la voz | `espeak-ng -v es-419 "hola"` en la Lenovo. Si eso suena pero el robot no, vuelve a correr `instalar.sh` (configura el audio del servicio). Los subtítulos salen igual. |
| Gira de más o de menos | Calibra `GIRO_90_S` (sección 4). |
| Dice "me atasqué" seguido | Una oruga patina o el sensor delantero no lee: revisa los cables del HC-SR04. |
| Se queda en "Espero datos de los sensores…" | La ESP32 no está mandando datos: cable USB, `journalctl -u robot-puente -f`. |
| Los botones de modo no hacen nada | Reglas de EMQX (sección 2). |
