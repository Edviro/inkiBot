#!/usr/bin/env python3
"""
==============================================================
 ESP32 SIMULADA  — para probar el cerebro SIN el robot

 Crea un puerto USB virtual que habla EXACTAMENTE igual que el
 firmware v3 de la ESP32 (JSON cada 500 ms, órdenes motor:/luz:,
 freno a 15 cm), y simula un robot dentro de una habitación con
 paredes y cajas. Los ultrasónicos "ven" las paredes de verdad.

   Terminal 1:  python3 lenovo/esp32_simulada.py
                (imprime algo como  /dev/pts/5)
   Terminal 2:  SERIAL_PORT=/dev/pts/5 .venv/bin/python lenovo/puente.py

 Luego abre la web y elige "Explorar".
 Cada 35 s aparece una "persona" (PIR=1) para probar el saludo.
==============================================================
"""

import json
import math
import os
import pty
import random
import select
import sys
import threading
import time
import tty

# Habitación de 4.2 m x 3.2 m (en cm) con dos cajas
ANCHO, ALTO = 420.0, 320.0
CAJAS = [(180, 120, 240, 180), (60, 230, 110, 290), (330, 40, 380, 90)]
RADIO = 13.0                       # tamaño del robot
VEL = float(os.environ.get("SIM_VEL", "35"))        # cm/s
GIRO = float(os.environ.get("SIM_GIRO", "150"))     # grados/s
PIR_CADA = float(os.environ.get("SIM_PIR_CADA", "35"))
TRAZA = os.environ.get("SIM_TRAZA", "")            # archivo para guardar el recorrido

estado = {
    "x": 70.0, "y": 70.0, "ang": 0.0,
    "motor": "parar", "modo_auto": True, "luz_manual": False,
    "del": -1.0, "tra": -1.0, "choques": 0, "tocando": False,
    "pir": False,
}
lock = threading.Lock()
inicio = time.monotonic()


def ocupado(x, y, margen=0.0):
    if x < margen or y < margen or x > ANCHO - margen or y > ALTO - margen:
        return True
    for (x1, y1, x2, y2) in CAJAS:
        if x1 - margen <= x <= x2 + margen and y1 - margen <= y <= y2 + margen:
            return True
    return False


def rayo(x, y, ang):
    dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    for d in range(0, 420):
        if ocupado(x + dx * d, y + dy * d):
            return float(d)
    return 999.0


def ultrasonico(atras=False):
    s = estado
    base = s["ang"] + (180 if atras else 0)
    ox = s["x"] + math.cos(math.radians(base)) * RADIO
    oy = s["y"] + math.sin(math.radians(base)) * RADIO
    d = min(rayo(ox, oy, base + a) for a in (-9, 0, 9))   # cono de ~18°
    d += random.uniform(-1, 1)
    if d < 2 or d > 400 or random.random() < 0.03:        # igual que el firmware: -1
        return -1.0
    return round(d, 2)


def fisica():
    try:
        _fisica()
    except Exception as e:  # si la física falla, que se note
        print("!!! ERROR EN LA FÍSICA:", repr(e), flush=True)
        os._exit(1)


def _fisica():
    ultimo = time.monotonic()
    traza = open(TRAZA, "w") if TRAZA else None
    n = 0
    while True:
        time.sleep(0.02)
        ahora = time.monotonic()
        dt = ahora - ultimo
        ultimo = ahora
        with lock:
            s = estado
            m = s["motor"]
            if m in ("izquierda", "derecha"):
                s["ang"] += (-1 if m == "izquierda" else 1) * GIRO * dt
            elif m in ("adelante", "atras"):
                sentido = 1 if m == "adelante" else -1
                nx = s["x"] + math.cos(math.radians(s["ang"])) * VEL * dt * sentido
                ny = s["y"] + math.sin(math.radians(s["ang"])) * VEL * dt * sentido
                if ocupado(nx, ny, RADIO):
                    if not s["tocando"]:
                        s["choques"] += 1
                        s["tocando"] = True
                        print(f"!!! CHOQUE #{s['choques']} en ({s['x']:.0f},{s['y']:.0f})", flush=True)
                else:
                    s["x"], s["y"] = nx, ny
                    s["tocando"] = False
            # persona que aparece cada PIR_CADA segundos durante 5 s
            if PIR_CADA > 0:
                t = (ahora - inicio) % PIR_CADA
                s["pir"] = (PIR_CADA - 6) < t < (PIR_CADA - 1)
            else:
                s["pir"] = False
            n += 1
            if traza and n % 5 == 0:
                traza.write(f"{ahora - inicio:.2f},{s['x']:.1f},{s['y']:.1f},{s['ang']:.0f},{m}\n")
                traza.flush()


def json_estado():
    s = estado
    luz = s["pir"] if s["modo_auto"] else s["luz_manual"]
    return json.dumps({
        "del": s["del"], "tra": s["tra"], "pir": 1 if s["pir"] else 0,
        "luz": 1 if luz else 0, "modo": "AUTO" if s["modo_auto"] else "MANUAL",
        "motor": s["motor"],
    }, separators=(",", ":"))


def main():
    maestro, esclavo = pty.openpty()
    tty.setraw(esclavo)
    ruta = os.ttyname(esclavo)
    print(ruta, flush=True)
    print(f"# ESP32 simulada en {ruta}  (vel {VEL} cm/s, giro {GIRO} °/s)", file=sys.stderr, flush=True)

    def escribir(linea):
        os.write(maestro, (linea + "\n").encode())

    threading.Thread(target=fisica, daemon=True).start()
    escribir("# ROBOT ESP32 IoT v3 (USB) - SIMULADA")
    buf = b""
    prox_sensores = time.monotonic()
    prox_reporte = time.monotonic()

    def freno():
        s = estado
        if s["motor"] == "adelante" and 0 < s["del"] < 15:
            s["motor"] = "parar"
            escribir('{"evento":"FRENO_OBSTACULO_DELANTE"}')
        elif s["motor"] == "atras" and 0 < s["tra"] < 15:
            s["motor"] = "parar"
            escribir('{"evento":"FRENO_OBSTACULO_DETRAS"}')

    while True:
        espera = max(0.0, prox_sensores - time.monotonic())
        r, _, _ = select.select([maestro], [], [], espera)
        if r:
            try:
                buf += os.read(maestro, 256)
            except OSError:
                buf = b""
            while b"\n" in buf:
                linea, buf = buf.split(b"\n", 1)
                orden = linea.decode(errors="ignore").strip().lower()
                if ":" not in orden:
                    continue
                tipo, valor = orden.split(":", 1)
                with lock:
                    if tipo == "motor" and valor in ("adelante", "atras", "izquierda", "derecha", "parar"):
                        estado["motor"] = valor
                        freno()
                    elif tipo == "luz" and valor in ("on", "off", "auto"):
                        estado["modo_auto"] = valor == "auto"
                        estado["luz_manual"] = valor == "on"
                    else:
                        continue
                    escribir(json_estado())

        if time.monotonic() >= prox_sensores:
            prox_sensores += 0.5
            with lock:
                estado["del"] = ultrasonico()
                estado["tra"] = ultrasonico(atras=True)
                freno()
                escribir(json_estado())

        if time.monotonic() >= prox_reporte:
            prox_reporte += 3
            s = estado
            print(f"[sim] pos=({s['x']:.0f},{s['y']:.0f}) ang={s['ang'] % 360:.0f}° "
                  f"motor={s['motor']} del={s['del']} tra={s['tra']} pir={int(s['pir'])} "
                  f"choques={s['choques']}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
