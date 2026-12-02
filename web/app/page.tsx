"use client";

// ============================================================
// CONTROL REMOTO (para el celular)
// Todo pasa por el broker MQTT: lee robot/sensores/* y
// robot/estado/*, y publica en robot/control/*.
// v4: modos del cerebro (manual / explorar / guardia),
//     saludar, bailar y hacer hablar al robot.
// ============================================================

import { useRef, useState } from "react";
import Cara from "./Cara";
import { useRobot, type Modo, type Motor } from "@/lib/useRobot";
import { MODOS_INFO, NOMBRE, colorDistancia, fmtCm, mensaje } from "@/lib/textos";

const FRASES = ["¡Hola a todos!", `Me llamo ${NOMBRE}`, "¿Cómo están?", "¡Gracias por venir!"];
const MAX_FRASE = 120;

function Pill({ ok, wait, texto }: { ok: boolean; wait?: boolean; texto: string }) {
  return (
    <span className="pill">
      <span className={`dot ${ok ? "ok" : wait ? "wait" : "off"}`} />
      {texto}
    </span>
  );
}

function Distancia({ label, d }: { label: string; d: number | null }) {
  const pct = d === null ? 0 : Math.max(4, 100 - Math.min(d, 100));
  return (
    <div className="card">
      <div className="card-label">{label}</div>
      <div className="card-valor" style={{ color: colorDistancia(d) }}>
        {fmtCm(d)}
        <small>cm</small>
      </div>
      <div className="barra">
        <i style={{ width: `${pct}%`, background: colorDistancia(d) }} />
      </div>
    </div>
  );
}

export default function Control() {
  const r = useRobot();
  const [pulsado, setPulsado] = useState<Motor | null>(null);
  const [texto, setTexto] = useState("");
  const [errorTexto, setErrorTexto] = useState("");
  const activo = useRef<Motor | null>(null);
  const listo = r.broker === "conectado" && r.esp32;
  const cerebroListo = listo && r.cerebro;

  // Mantener presionado = se mueve; soltar = para.
  const empezar = (m: Motor) => (e: React.PointerEvent<HTMLButtonElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    activo.current = m;
    setPulsado(m);
    r.mover(m);
  };
  const soltar = () => {
    if (!activo.current) return;
    activo.current = null;
    setPulsado(null);
    r.mover("parar");
  };

  const flecha = (m: Motor, clase: string, icono: string) => (
    <button
      className={`btn ${clase} ${pulsado === m || (!pulsado && r.motor === m) ? "activo" : ""}`}
      disabled={!listo}
      onPointerDown={empezar(m)}
      onPointerUp={soltar}
      onPointerCancel={soltar}
      onContextMenu={(e) => e.preventDefault()}
      aria-label={m}
    >
      {icono}
    </button>
  );

  const enviarFrase = (f: string) => {
    const limpia = f.trim();
    if (!limpia) {
      setErrorTexto("Escribe una frase primero");
      return;
    }
    r.decir(limpia.slice(0, MAX_FRASE));
    setTexto("");
    setErrorTexto("");
  };

  const luzSel = r.luzModo === "AUTO" ? "auto" : r.luz ? "on" : "off";

  return (
    <main className="ctl">
      <header className="ctl-top">
        <div>
          <h1 className="ctl-nombre">{NOMBRE}</h1>
          <div className="ctl-sub">Control remoto · MQTT</div>
        </div>
        <div className="pills">
          <Pill ok={r.broker === "conectado"} wait={r.broker === "conectando"} texto="Broker" />
          <Pill ok={r.esp32} texto="ESP32" />
          <Pill ok={r.cerebro} texto="Cerebro" />
        </div>
      </header>

      <div className="cara-mini">
        <Cara mood={r.mood} motor={r.motor} luz={r.luz} hablando={r.hablando} fondo="#0d1220" />
        <div className="cara-msg" aria-live="polite">
          {r.frase ? `“${r.frase}”` : mensaje(r)}
        </div>
      </div>

      {r.eventoReciente?.startsWith("FRENO") && (
        <div className="aviso">⚠ Freno automático: obstáculo {r.eventoReciente.endsWith("DELANTE") ? "delante" : "detrás"}</div>
      )}

      {/* ---------------- CEREBRO ---------------- */}
      <div className="seccion-titulo">
        Cerebro
        <span>{r.cerebro ? `modo ${MODOS_INFO[r.modo].nombre.toLowerCase()}` : "no conectado"}</span>
      </div>

      {listo && !r.cerebro && (
        <div className="aviso-suave">
          La Lenovo todavía usa el puente antiguo. Para usar los modos, copia <b>puente.py</b> y{" "}
          <b>cerebro.py</b> nuevos a la Lenovo y reinicia el servicio (está en la guía).
        </div>
      )}

      <div className="modos" role="radiogroup" aria-label="Modo del robot">
        {(Object.keys(MODOS_INFO) as Modo[]).map((m) => (
          <button
            key={m}
            role="radio"
            aria-checked={r.modo === m}
            className={`modo ${r.modo === m && r.cerebro ? "sel" : ""}`}
            disabled={!cerebroListo}
            onClick={() => r.ponerModo(m)}
          >
            {MODOS_INFO[m].nombre}
            <small>{MODOS_INFO[m].detalle}</small>
          </button>
        ))}
      </div>

      <div className="acciones">
        <button className="accion" disabled={!cerebroListo} onClick={() => r.accion("saludar")}>
          👋 Saludar
        </button>
        <button className="accion" disabled={!cerebroListo} onClick={() => r.accion("bailar")}>
          🎵 Bailar
        </button>
      </div>

      <form
        className="decir"
        onSubmit={(e) => {
          e.preventDefault();
          enviarFrase(texto);
        }}
      >
        <input
          value={texto}
          maxLength={MAX_FRASE}
          placeholder={`Escribe algo para que ${NOMBRE} lo diga`}
          aria-label={`Frase para que ${NOMBRE} la diga en voz alta`}
          onChange={(e) => {
            setTexto(e.target.value);
            if (errorTexto) setErrorTexto("");
          }}
          disabled={!cerebroListo}
        />
        <button type="submit" disabled={!cerebroListo}>
          Decir
        </button>
      </form>
      {errorTexto && <div className="form-error">{errorTexto}</div>}
      <div className="frases">
        {FRASES.map((f) => (
          <button key={f} disabled={!cerebroListo} onClick={() => enviarFrase(f)}>
            {f}
          </button>
        ))}
      </div>

      {/* ---------------- SENSORES ---------------- */}
      <div className="seccion-titulo">
        Sensores
        <span>{r.enVivo ? "en vivo" : "sin datos"}</span>
      </div>
      <div className="grid2">
        <Distancia label="Delantero" d={r.delantero} />
        <Distancia label="Trasero" d={r.trasero} />
        <div className="card">
          <div className="card-label">Presencia (PIR)</div>
          <div className="card-valor texto" style={{ color: r.pir ? "var(--ambar)" : "var(--texto)" }}>
            {r.pir ? "Movimiento" : "Nadie"}
          </div>
        </div>
        <div className="card">
          <div className="card-label">Luz</div>
          <div className="card-valor texto" style={{ color: r.luz ? "var(--ambar)" : "var(--texto)" }}>
            {r.luz ? "Encendida" : "Apagada"}
            <small style={{ fontFamily: "var(--mono)" }}>{r.luzModo === "AUTO" ? "auto" : "manual"}</small>
          </div>
        </div>
      </div>

      {/* ---------------- MOVIMIENTO ---------------- */}
      <div className="seccion-titulo">
        Movimiento
        <span>motor: {r.motor}</span>
      </div>
      {r.cerebro && r.modo !== "manual" && (
        <div className="aviso-suave">
          {NOMBRE} está en modo <b>{MODOS_INFO[r.modo].nombre}</b>. Si tocas una flecha o STOP, vuelve a manual.
        </div>
      )}
      <div className="pad">
        {flecha("adelante", "arriba", "▲")}
        {flecha("izquierda", "izq", "◀")}
        <button className="btn stop" disabled={!listo} onClick={() => r.mover("parar")}>
          STOP
        </button>
        {flecha("derecha", "der", "▶")}
        {flecha("atras", "abajo", "▼")}
      </div>
      <div className="pad-nota">Mantén presionado para moverte · suelta para parar</div>

      <div className="seccion-titulo">Luz</div>
      <div className="seg">
        <button className={luzSel === "on" ? "on" : ""} disabled={!listo} onClick={() => r.ponerLuz("on")}>
          Encender
        </button>
        <button className={luzSel === "off" ? "off" : ""} disabled={!listo} onClick={() => r.ponerLuz("off")}>
          Apagar
        </button>
        <button className={luzSel === "auto" ? "auto" : ""} disabled={!listo} onClick={() => r.ponerLuz("auto")}>
          Auto (PIR)
        </button>
      </div>

      <div className="seccion-titulo">
        Mensajes del broker
        <span>
          <span style={{ color: "var(--cian)" }}>← recibe</span> · <span style={{ color: "var(--ambar)" }}>→ envía</span>
        </span>
      </div>
      <div className="log">
        {r.log.length === 0 && <div className="h">Sin mensajes todavía…</div>}
        {r.log.map((l, i) => (
          <div key={i}>
            <span className="h">{new Date(l.t).toLocaleTimeString("es-PE", { hour12: false })} </span>
            <span className={l.dir}>{l.dir === "in" ? "←" : "→"} </span>
            {l.topic} <span className={l.dir}>{l.value}</span>
          </div>
        ))}
      </div>

      <p className="pie">
        <a href="/cara">Ver pantalla del robot</a>
      </p>
    </main>
  );
}
