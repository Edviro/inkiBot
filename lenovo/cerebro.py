#!/usr/bin/env python3
"""
==============================================================
 CEREBRO DE INKI  (corre dentro de puente.py, en la Lenovo)

 La ESP32 NO cambia: sigue recibiendo "motor:adelante",
 "luz:on", etc. por el cable USB. Lo nuevo es que ahora la
 Lenovo también puede decidir sola qué orden mandar.

 Modos (se eligen desde la web, topic robot/control/modo):
   manual    -> solo obedece a la web / app (como antes)
   explorar  -> camina solo, esquiva obstáculos mirando a los
                lados, y saluda si ve a alguien
   guardia   -> se queda quieto vigilando; saluda al que llega

 Acciones sueltas (robot/control/accion):  saludar | bailar
 Hacer hablar (robot/control/decir):       cualquier texto

 Lo que piensa y dice lo publica en el broker para que la
 carita lo muestre:
   robot/estado/modo        manual | explorar | guardia
   robot/estado/pensamiento texto ("Miro a la izquierda…")
   robot/estado/expresion   feliz | curioso | alerta | saludo | ...
   robot/estado/habla       lo que está diciendo (subtítulos)

 Seguridad:
   - Arranca SIEMPRE en manual.
   - Si tocas una flecha en la web, vuelve a manual al instante.
   - Si no llegan datos de la ESP32, se detiene.
   - Explorar tiene tiempo máximo (EXPLORAR_MAX_S) y luego para.
   - La ESP32 conserva su freno propio a 15 cm.
==============================================================
"""

import os
import random
import re
import shutil
import subprocess
import threading
import time
from collections import deque


# --------------------------------------------------------------
# Ajustes (se pueden cambiar en config.env sin tocar el código)
# --------------------------------------------------------------

def _num(nombre, defecto):
    try:
        return float(os.environ.get(nombre, defecto))
    except ValueError:
        return float(defecto)


NOMBRE = os.environ.get("ROBOT_NOMBRE", "INKI")

OBSTACULO_CM = _num("OBSTACULO_CM", 45)    # a esta distancia empieza a esquivar
CERCA_CM = _num("CERCA_CM", 25)            # tan cerca que primero retrocede
PASO_S = _num("PASO_S", 0.5)               # cuánto avanza en cada pasito
PAUSA_S = _num("PAUSA_S", 0.2)             # pausa entre pasitos (0 = sin pausa)
GIRO_90_S = _num("GIRO_90_S", 0.6)         # segundos que tarda en girar 90°  (¡calibrar!)
MENEO_S = _num("MENEO_S", 0.18)            # contoneo al saludar
EXPLORAR_MAX_S = _num("EXPLORAR_MAX_S", 300)
SALUDO_ESPERA_S = _num("SALUDO_ESPERA_S", 20)   # no saludar otra vez antes de esto
SALUDO_MENEO = os.environ.get("SALUDO_MENEO", "1") == "1"
DATOS_VIEJOS_S = 1.5                       # sin datos de la ESP32 -> se detiene
MODO_INICIAL = os.environ.get("MODO_INICIAL", "manual")

VOZ_ACTIVA = os.environ.get("VOZ_ACTIVA", "1") == "1"
VOZ = os.environ.get("VOZ", "es-419")
VOZ_VELOCIDAD = os.environ.get("VOZ_VELOCIDAD", "150")
VOZ_TONO = os.environ.get("VOZ_TONO", "60")

MODOS = ("manual", "explorar", "guardia")
ACCIONES = ("saludar", "bailar")

SALUDOS = [
    "¡Hola! Soy {n}, tu robot amigo.",
    "¡Hola, hola! Qué bueno verte.",
    "¡Te vi! Hola, ¿cómo estás?",
    "¡Hola! ¿Quieres aprender conmigo?",
]
OBSTACULO_FRASES = ["Uy, algo adelante.", "Por aquí no paso.", "Mmm, hay algo en el camino."]


# --------------------------------------------------------------
# Voz (espeak-ng por los parlantes de la Lenovo)
# --------------------------------------------------------------

class Voz:
    def __init__(self, log):
        self.log = log
        self.proc = None
        self.programa = shutil.which("espeak-ng") or shutil.which("espeak")
        if not VOZ_ACTIVA:
            self.log("Voz desactivada (VOZ_ACTIVA=0)")
        elif not self.programa:
            self.log("Voz: no encontré espeak-ng (sudo apt install espeak-ng). Solo habrá subtítulos.")

    def hablando(self):
        return self.proc is not None and self.proc.poll() is None

    def decir(self, texto):
        if not VOZ_ACTIVA or not self.programa:
            return
        # Quita emojis y símbolos raros para que no los lea en voz alta
        limpio = re.sub(r"[^\w\s¿?¡!.,;:'\"()-]", " ", texto, flags=re.UNICODE).strip()
        if not limpio:
            return
        if self.hablando():
            self.proc.terminate()
        try:
            # El texto va por stdin: nunca se interpreta como opción del programa
            self.proc = subprocess.Popen(
                [self.programa, "-v", VOZ, "-s", VOZ_VELOCIDAD, "-p", VOZ_TONO, "--stdin"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.proc.stdin.write(limpio.encode("utf-8"))
            self.proc.stdin.close()
        except OSError as e:
            self.log("Voz: error", e)
            self.proc = None


# --------------------------------------------------------------
# El cerebro
# --------------------------------------------------------------

class Cerebro:
    TICK = 0.1  # piensa 10 veces por segundo

    def __init__(self, enviar, publicar, log):
        """
        enviar(texto)                 -> manda "motor:x" / "luz:x" a la ESP32
        publicar(topic, valor, retener) -> publica en el broker
        """
        self._enviar = enviar
        self._pub = publicar
        self.log = log
        self.voz = Voz(log)
        self.lock = threading.RLock()

        self.modo = "manual"
        self.modo_desde = time.monotonic()
        self.rutina = None
        self.rutina_nombre = ""

        # Lo último que mandó la ESP32
        self.del_crudo = None
        self.tra_crudo = None
        self.hist_del = deque(maxlen=6)
        self.hist_tra = deque(maxlen=6)
        self.pir = False
        self.luz_on = False
        self.luz_modo = "AUTO"
        self.t_dato = 0.0
        self.t_freno = 0.0
        self.t_pir_flanco = 0.0

        self.motor_actual = "parar"
        self.quieto_desde = time.monotonic()
        self.ultimo_saludo = -1e9
        self.ultima_frase_obstaculo = -1e9

        self._pens = None
        self._expr = None

    # ---------------------------------------------- arranque
    def iniciar(self):
        self.publicar_estado()
        modo = MODO_INICIAL if MODO_INICIAL in MODOS else "manual"
        if modo != "manual":
            self.set_modo(modo)
        threading.Thread(target=self._bucle, daemon=True, name="cerebro").start()
        self.log("Cerebro listo. Modo:", self.modo)

    def publicar_estado(self):
        """Se llama también al reconectar al broker."""
        self._pub("robot/estado/modo", self.modo, True)
        self._pub("robot/estado/pensamiento", self._pens or "", True)
        self._pub("robot/estado/expresion", self._expr or "feliz", True)

    # ---------------------------------------------- entradas
    def on_telemetria(self, d):
        """Cada línea JSON de la ESP32 (cada 500 ms o tras una orden)."""
        ahora = time.monotonic()
        with self.lock:
            self.del_crudo = self._cm(d.get("del"))
            self.tra_crudo = self._cm(d.get("tra"))
            if self.del_crudo is not None:
                self.hist_del.append((ahora, self.del_crudo))
            if self.tra_crudo is not None:
                self.hist_tra.append((ahora, self.tra_crudo))
            pir = bool(d.get("pir"))
            if pir and not self.pir:
                self.t_pir_flanco = ahora
            self.pir = pir
            self.luz_on = bool(d.get("luz"))
            self.luz_modo = "AUTO" if d.get("modo") == "AUTO" else "MANUAL"
            self.t_dato = ahora

    def on_evento(self, evento):
        if str(evento).startswith("FRENO"):
            with self.lock:
                self.t_freno = time.monotonic()
                self.motor_actual = "parar"

    def orden_motor(self, valor):
        """Orden de la web/app: SIEMPRE manda el humano."""
        with self.lock:
            if self.modo != "manual" or self.rutina is not None:
                self._cancelar()
                if self.modo != "manual":
                    self.log("Control manual desde la web: salgo de", self.modo)
                    self._cambiar_modo("manual")
                    self.pensar("Tú manejas", "feliz")
            self.motor(valor)

    def set_modo(self, modo, motivo=""):
        modo = modo.strip().lower()
        if modo not in MODOS:
            self.log("Modo desconocido:", modo)
            return
        with self.lock:
            self._cancelar()
            self.motor("parar")
            self._cambiar_modo(modo)
            if modo == "manual":
                self.pensar("", "feliz")
                self.decir("Modo manual. Tú manejas.")
            elif modo == "explorar":
                self.rutina = self.rutina_explorar(inicio=True)
                self.rutina_nombre = "explorar"
            elif modo == "guardia":
                self.rutina = self.rutina_guardia(inicio=True, motivo=motivo)
                self.rutina_nombre = "guardia"

    def accion(self, nombre):
        nombre = nombre.strip().lower()
        if nombre not in ACCIONES:
            self.log("Acción desconocida:", nombre)
            return
        with self.lock:
            self._cancelar()
            self.rutina = self.rutina_saludar() if nombre == "saludar" else self.rutina_bailar()
            self.rutina_nombre = nombre

    def decir(self, texto, publicar=True):
        texto = re.sub(r"[\x00-\x1f]", " ", str(texto)).strip()[:200]
        if not texto:
            return
        self.log(f"{NOMBRE} dice:", texto)
        if publicar:
            self._pub("robot/estado/habla", texto, False)
        self.voz.decir(texto)

    # ---------------------------------------------- ayudas
    @staticmethod
    def _cm(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v if v > 0 else None

    def _efectiva(self, crudo, hist):
        """
        Distancia "con sentido común":
        - Si el sensor no devuelve eco (-1) justo después de ver algo
          cerca, asumimos que seguimos cerca (pegado a la pared el
          HC-SR04 también devuelve -1).
        - Si hay dos lecturas recientes, usamos la menor (más prudente).
        Devuelve None si el camino parece libre (sin eco = lejos).
        """
        ahora = time.monotonic()
        recientes = [v for t, v in hist if ahora - t < 1.2]
        if crudo is None:
            if recientes and min(recientes) < 40:
                return min(recientes)
            return None
        if len(recientes) >= 2:
            return min(recientes[-2:])
        return crudo

    def delante(self):
        return self._efectiva(self.del_crudo, self.hist_del)

    def detras(self):
        return self._efectiva(self.tra_crudo, self.hist_tra)

    @staticmethod
    def libre(d, umbral):
        return d is None or d > umbral

    def datos_viejos(self):
        return time.monotonic() - self.t_dato > DATOS_VIEJOS_S

    def motor(self, valor):
        if valor != self.motor_actual:
            if valor == "parar":
                self.quieto_desde = time.monotonic()
            self.motor_actual = valor
        self._enviar("motor:" + valor)

    def luz(self, valor):
        self._enviar("luz:" + valor)

    def pensar(self, texto, expresion=None):
        if texto != self._pens:
            self._pens = texto
            self._pub("robot/estado/pensamiento", texto, True)
            if texto:
                self.log("Pienso:", texto)
        if expresion and expresion != self._expr:
            self._expr = expresion
            self._pub("robot/estado/expresion", expresion, True)

    def _cambiar_modo(self, modo):
        self.modo = modo
        self.modo_desde = time.monotonic()
        self._pub("robot/estado/modo", modo, True)
        self.log("Modo:", modo)

    def _cancelar(self):
        if self.rutina is not None:
            self.rutina.close()
            self.rutina = None
            self.rutina_nombre = ""
            self.motor("parar")

    # ---------------------------------------------- bloques de movimiento
    # Las rutinas son "generadores": avanzan un poquito en cada TICK
    # (cada 100 ms) y se pueden interrumpir en cualquier momento.

    def esperar(self, segundos):
        fin = time.monotonic() + segundos
        while True:
            yield                      # siempre cede el turno al menos una vez
            if time.monotonic() >= fin:
                return

    def mover(self, orden, segundos, umbral=None):
        """Mueve un rato y para. Se corta solo si aparece algo cerca."""
        umbral = CERCA_CM if umbral is None else umbral
        inicio = time.monotonic()
        self.motor(orden)
        completo = True
        while True:
            yield
            if time.monotonic() - inicio >= segundos:
                break
            if self.datos_viejos():
                self.pensar("No recibo datos de la ESP32… me detengo", "pensando")
                completo = False
                break
            if self.t_freno > inicio:          # frenó la propia ESP32
                completo = False
                break
            if orden == "adelante" and not self.libre(self.delante(), umbral):
                completo = False
                break
            if orden == "atras" and not self.libre(self.detras(), umbral):
                completo = False
                break
        self.motor("parar")
        if orden in ("izquierda", "derecha"):
            # cambió de dirección: lo que vio antes ya no sirve
            self.hist_del.clear()
            self.hist_tra.clear()
        return completo

    def medir(self):
        """Espera una lectura NUEVA del sensor delantero (ya quieto)."""
        desde = time.monotonic() + 0.15
        limite = desde + 1.5
        while time.monotonic() < limite:
            yield
            if self.t_dato > desde:
                return self.del_crudo
        return None

    def girar(self, lado, grados):
        return (yield from self.mover(lado, GIRO_90_S * grados / 90.0))

    # ---------------------------------------------- rutinas
    def rutina_explorar(self, inicio=False):
        if inicio:
            self.pensar("¡A explorar!", "curioso")
            self.decir("¡Voy a explorar!")
            yield from self.esperar(1.2)
        pasos = 0
        avance = []   # distancia delantera al final de cada pasito
        while True:
            if self.datos_viejos():
                self.motor("parar")
                self.pensar("Espero datos de los sensores…", "pensando")
                yield from self.esperar(0.5)
                continue

            d = self.delante()
            if not self.libre(d, CERCA_CM):
                yield from self.rutina_esquivar(d, muy_cerca=True)
                pasos, avance = 0, []
            elif not self.libre(d, OBSTACULO_CM):
                yield from self.rutina_esquivar(d, muy_cerca=False)
                pasos, avance = 0, []
            elif self.atascado(avance):
                yield from self.rutina_atasco()
                pasos, avance = 0, []
            elif pasos >= 8 and random.random() < 0.12:
                yield from self.rutina_curiosidad()
                pasos, avance = 0, []
            else:
                txt = "Explorando… camino libre" if d is None else f"Explorando… libre {d:.0f} cm"
                self.pensar(txt, "feliz")
                yield from self.mover("adelante", PASO_S, umbral=OBSTACULO_CM)
                pasos += 1
                if PAUSA_S > 0:
                    yield from self.esperar(PAUSA_S)
                avance = (avance + [self.del_crudo])[-4:]

    @staticmethod
    def atascado(avance):
        """
        Si avanzó 4 pasitos y la pared de enfrente sigue a la misma
        distancia, las orugas no están avanzando: algo lo traba
        (una esquina que el sensor no ve, una alfombra, un cable…).
        """
        if len(avance) < 4 or any(v is None for v in avance):
            return False
        return max(avance) - min(avance) < 6

    def rutina_atasco(self):
        self.motor("parar")
        self.pensar("¡Creo que me atasqué! Retrocedo y giro", "pensando")
        self.decir("Uy, creo que me atasqué.")
        if self.libre(self.detras(), 30):
            yield from self.mover("atras", 0.6)
        yield from self.girar(random.choice(["izquierda", "derecha"]), random.randint(70, 140))
        yield from self.medir()

    def rutina_esquivar(self, d, muy_cerca):
        self.motor("parar")
        dist = f"{d:.0f} cm" if d is not None else "muy cerca"
        self.pensar(f"¡Obstáculo a {dist}! Busco otro camino", "alerta")
        if time.monotonic() - self.ultima_frase_obstaculo > 10:
            self.ultima_frase_obstaculo = time.monotonic()
            self.decir(random.choice(OBSTACULO_FRASES))
        yield from self.esperar(0.3)

        if muy_cerca:
            if self.libre(self.detras(), 30):
                self.pensar("Está muy cerca… retrocedo un poquito", "alerta")
                yield from self.mover("atras", 0.45)
            else:
                self.pensar("Tengo cosas adelante y atrás… giro en mi sitio", "pensando")

        # Mira a ambos lados y elige el que tenga más espacio
        self.pensar("Miro a la izquierda…", "curioso")
        yield from self.girar("izquierda", 45)
        izq = yield from self.medir()
        self.pensar("Ahora a la derecha…", "curioso")
        yield from self.girar("derecha", 90)
        der = yield from self.medir()

        vi = izq if izq is not None else 400
        vd = der if der is not None else 400
        if max(vi, vd) < OBSTACULO_CM:
            self.pensar("Todo bloqueado… doy media vuelta", "pensando")
            yield from self.girar("derecha", 135)
        elif vi > vd:
            self.pensar(f"La izquierda tiene más espacio ({vi:.0f} cm)", "feliz")
            yield from self.girar("izquierda", 90)
        else:
            self.pensar(f"Voy por la derecha ({vd:.0f} cm)", "feliz")
        yield from self.medir()   # lectura fresca en la nueva dirección

    def rutina_curiosidad(self):
        self.motor("parar")
        self.pensar("Mmm… ¿hay alguien por aquí?", "curioso")
        yield from self.esperar(2.0)   # quieto: el PIR puede detectar personas
        lado = random.choice(["izquierda", "derecha"])
        self.pensar("¿Qué habrá por allá?", "curioso")
        yield from self.girar(lado, random.randint(40, 120))
        yield from self.medir()

    def rutina_guardia(self, inicio=False, motivo=""):
        self.motor("parar")
        if inicio:
            if motivo == "cansado":
                self.pensar("Uf… ya exploré bastante", "cansado")
                self.decir("Ya exploré bastante. Ahora me quedo vigilando.")
                yield from self.esperar(3.0)
            else:
                self.decir("Modo guardia. Me quedo quieto y atento.")
        while True:
            if self.datos_viejos():
                self.pensar("Espero datos de los sensores…", "pensando")
            else:
                self.pensar("Vigilando… avísame si llegas 👀", "vigilante")
            yield from self.esperar(0.5)

    def rutina_saludar(self):
        self.motor("parar")
        self.ultimo_saludo = time.monotonic()
        self.pensar("¡Veo a alguien! Saludando 👋", "saludo")
        self.decir(random.choice(SALUDOS).format(n=NOMBRE))
        luz_antes = "auto" if self.luz_modo == "AUTO" else ("on" if self.luz_on else "off")
        if SALUDO_MENEO:
            for i in range(3):
                self.luz("on" if i % 2 == 0 else "off")
                yield from self.mover("izquierda", MENEO_S)
                yield from self.mover("derecha", MENEO_S)
        else:
            for i in range(4):
                self.luz("on" if i % 2 == 0 else "off")
                yield from self.esperar(0.35)
        self.luz(luz_antes)
        yield from self.esperar(2.5)

    def rutina_bailar(self):
        self.motor("parar")
        self.pensar("¡A bailar! 🎵", "baile")
        self.decir("¡A bailar!")
        luz_antes = "auto" if self.luz_modo == "AUTO" else ("on" if self.luz_on else "off")
        pasos = [("izquierda", 0.25), ("derecha", 0.25), ("izquierda", 0.25), ("derecha", 0.25),
                 ("adelante", 0.3), ("atras", 0.3), ("derecha", GIRO_90_S * 4)]
        for i, (orden, seg) in enumerate(pasos):
            self.luz("on" if i % 2 == 0 else "off")
            yield from self.mover(orden, seg)
            yield from self.esperar(0.1)
        self.luz(luz_antes)
        self.pensar("¡Tachán! ✨", "saludo")
        self.decir("¡Tachán!")
        yield from self.esperar(2.0)

    # ---------------------------------------------- bucle principal
    def _bucle(self):
        while True:
            time.sleep(self.TICK)
            with self.lock:
                try:
                    self._tick()
                except Exception as e:  # nunca dejar los motores andando por un error
                    self.log("Error en el cerebro:", repr(e))
                    self.rutina = None
                    self.motor("parar")

    def _tick(self):
        ahora = time.monotonic()

        # 1) Se cansa de explorar
        if self.modo == "explorar" and ahora - self.modo_desde > EXPLORAR_MAX_S:
            self.log("Tiempo máximo de exploración")
            self.set_modo("guardia", motivo="cansado")
            return

        # 2) ¿Llegó alguien? (PIR) -> saludar
        if (self.modo in ("explorar", "guardia")
                and self.rutina_nombre not in ("saludar", "bailar")
                and self.t_pir_flanco > self.ultimo_saludo
                and ahora - self.ultimo_saludo > SALUDO_ESPERA_S
                and ahora - self.t_pir_flanco < 1.0):
            # En movimiento el PIR se confunde: solo cuenta si estaba quieto
            if self.modo == "guardia" or (self.motor_actual == "parar" and ahora - self.quieto_desde > 1.2):
                self._cancelar()
                self.rutina = self.rutina_saludar()
                self.rutina_nombre = "saludar"

        # 3) Sin tarea: vuelve a la rutina de su modo
        if self.rutina is None:
            if self.modo == "explorar":
                self.rutina = self.rutina_explorar()
                self.rutina_nombre = "explorar"
            elif self.modo == "guardia":
                self.rutina = self.rutina_guardia()
                self.rutina_nombre = "guardia"
            else:
                return

        # 4) Avanza la rutina un pasito
        try:
            next(self.rutina)
        except StopIteration:
            self.rutina = None
            self.rutina_nombre = ""
            self.motor("parar")
            if self.modo == "manual":
                self.pensar("", "feliz")
