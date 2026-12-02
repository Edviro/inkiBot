"use client";

import { useEffect, useState } from "react";
import type { Mood, Motor } from "@/lib/useRobot";

// ============================================================
// Carita de INKI en SVG.
// - 10 expresiones (mood) que manda el cerebro o los sensores
// - mira hacia donde se mueve y, quieto, mira alrededor solo
// - parpadea, mueve la boca al hablar, saluda con la mano
// ============================================================

const COLOR: Record<Mood, string> = {
  feliz: "#5eead4",
  sorpresa: "#fde047",
  alerta: "#fb7185",
  dormido: "#475569",
  saludo: "#5eead4",
  baile: "#c4b5fd",
  curioso: "#7dd3fc",
  pensando: "#a5b4fc",
  cansado: "#94a3b8",
  vigilante: "#5eead4",
};

const MIRADA: Record<Motor, [number, number]> = {
  parar: [0, 0],
  adelante: [0, -10],
  atras: [0, 12],
  izquierda: [-28, 0],
  derecha: [28, 0],
};

// Forma de cada ojo: [ancho, alto, radio]
type Forma = [number, number, number];
const OJOS: Record<Mood, { izq: Forma; der: Forma; sonrisa: boolean }> = {
  feliz: { izq: [74, 86, 32], der: [74, 86, 32], sonrisa: true },
  saludo: { izq: [74, 86, 32], der: [74, 86, 32], sonrisa: true },
  baile: { izq: [74, 86, 32], der: [74, 86, 32], sonrisa: true },
  sorpresa: { izq: [80, 110, 36], der: [80, 110, 36], sonrisa: false },
  alerta: { izq: [92, 96, 28], der: [92, 96, 28], sonrisa: false },
  dormido: { izq: [74, 8, 4], der: [74, 8, 4], sonrisa: false },
  curioso: { izq: [78, 104, 34], der: [70, 66, 28], sonrisa: false },
  pensando: { izq: [70, 80, 30], der: [70, 80, 30], sonrisa: false },
  cansado: { izq: [74, 30, 14], der: [74, 30, 14], sonrisa: false },
  vigilante: { izq: [84, 46, 20], der: [84, 46, 20], sonrisa: false },
};

// Hacia dónde mira según el ánimo (si no se está moviendo)
const MIRADA_MOOD: Partial<Record<Mood, [number, number]>> = {
  dormido: [0, 8],
  pensando: [22, -18],
  cansado: [0, 12],
};

const MIRA_SOLO: Mood[] = ["feliz", "sorpresa", "saludo"];

export default function Cara({
  mood,
  motor = "parar",
  luz = false,
  hablando = false,
  fondo = "#05070d",
}: {
  mood: Mood;
  motor?: Motor;
  luz?: boolean;
  hablando?: boolean;
  fondo?: string;
}) {
  const [parpadeo, setParpadeo] = useState(false);
  const [vistazo, setVistazo] = useState<[number, number]>([0, 0]);

  // Parpadeo aleatorio cada 2.5–5.5 s
  useEffect(() => {
    if (mood === "dormido") return;
    let t: ReturnType<typeof setTimeout>;
    const ciclo = () => {
      t = setTimeout(() => {
        setParpadeo(true);
        setTimeout(() => setParpadeo(false), 140);
        ciclo();
      }, 2500 + Math.random() * 3000);
    };
    ciclo();
    return () => clearTimeout(t);
  }, [mood]);

  // Quieto y contento: mira alrededor de vez en cuando (se ve vivo)
  const miraSolo = MIRA_SOLO.includes(mood) && motor === "parar";
  useEffect(() => {
    if (!miraSolo) {
      setVistazo([0, 0]);
      return;
    }
    let t: ReturnType<typeof setTimeout>;
    const ciclo = () => {
      t = setTimeout(() => {
        setVistazo(
          Math.random() < 0.35
            ? [0, 0]
            : [Math.round(Math.random() * 44 - 22), Math.round(Math.random() * 18 - 10)],
        );
        ciclo();
      }, 1600 + Math.random() * 2600);
    };
    ciclo();
    return () => clearTimeout(t);
  }, [miraSolo]);

  const color = COLOR[mood];
  const forma = OJOS[mood];
  const [mx, my] =
    motor !== "parar" && mood !== "dormido"
      ? MIRADA[motor]
      : MIRADA_MOOD[mood] ?? (miraSolo ? vistazo : [0, 0]);
  const escalaY = parpadeo ? 0.08 : 1;
  const celebra = mood === "saludo" || mood === "baile";
  const ver = (b: boolean) => ({ opacity: b ? 1 : 0, transition: "opacity 220ms ease" });

  const ojo = (cx: number, [ancho, alto, rx]: Forma) => (
    <g>
      <rect
        filter="url(#brillo)"
        x={cx - ancho / 2}
        y={115 - alto / 2}
        width={ancho}
        height={alto}
        rx={rx}
        fill={color}
        style={{
          transformBox: "fill-box",
          transformOrigin: "center",
          transform: `scaleY(${escalaY})`,
          transition: "all 260ms ease, transform 90ms ease",
        }}
      />
      {/* "Mejilla" que tapa la parte de abajo del ojo: da la sonrisa ^ ^ */}
      <ellipse
        cx={cx}
        cy={178}
        rx={64}
        ry={44}
        fill={fondo}
        style={ver(forma.sonrisa)}
      />
    </g>
  );

  return (
    <svg
      viewBox="0 0 400 300"
      role="img"
      aria-label={`Cara del robot: ${mood}${hablando ? ", hablando" : ""}`}
      style={{ width: "100%", height: "100%", overflow: "visible" }}
    >
      <defs>
        <filter id="brillo" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <g className={mood === "baile" ? "cara-rebote" : undefined}>
        {/* Ojos y cejas: siguen la mirada */}
        <g
          style={{
            transform: `translate(${mx}px, ${my}px)`,
            transition: "transform 380ms cubic-bezier(.3,1.4,.5,1)",
          }}
        >
          <g className={mood === "curioso" ? "ojos-mirar" : mood === "vigilante" ? "ojos-escanear" : undefined}>
            {ojo(125, forma.izq)}
            {ojo(275, forma.der)}

            <g
              filter="url(#brillo)"
              fill="none"
              stroke={color}
              strokeWidth={9}
              strokeLinecap="round"
              style={{ transition: "stroke 300ms" }}
            >
              {/* enojado / alerta */}
              <path d="M90 50 L158 70" style={ver(mood === "alerta")} />
              <path d="M310 50 L242 70" style={ver(mood === "alerta")} />
              {/* una ceja levantada: curioso */}
              <path d="M90 42 Q125 20 160 40" style={ver(mood === "curioso")} />
              {/* pensando: ceja derecha arriba */}
              <path d="M244 50 Q275 34 306 48" style={ver(mood === "pensando")} />
              {/* cansado: cejas caídas hacia afuera */}
              <path d="M92 86 L156 76" style={ver(mood === "cansado")} />
              <path d="M308 86 L244 76" style={ver(mood === "cansado")} />
            </g>
          </g>
        </g>

        {/* Rubor cuando saluda o baila */}
        <g fill="#f472b6" style={ver(celebra)}>
          <ellipse cx="88" cy="176" rx="24" ry="11" opacity=".45" />
          <ellipse cx="312" cy="176" rx="24" ry="11" opacity=".45" />
        </g>

        {/* Boca */}
        <g
          filter="url(#brillo)"
          fill="none"
          stroke={color}
          strokeWidth={10}
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{ transition: "stroke 300ms" }}
        >
          {/* hablando: la boca se abre y se cierra */}
          <ellipse
            className={hablando ? "boca-hablar" : undefined}
            cx="200"
            cy="234"
            rx="24"
            ry="15"
            fill={color}
            fillOpacity={0.85}
            style={ver(hablando && mood !== "dormido")}
          />
          <g style={ver(!hablando || mood === "dormido")}>
            <path d="M160 222 Q200 256 240 222" style={ver(mood === "feliz")} />
            <path
              d="M156 220 Q200 276 244 220 Q200 234 156 220 Z"
              fill={color}
              fillOpacity={0.85}
              style={ver(celebra)}
            />
            <ellipse cx="200" cy="236" rx="22" ry="18" style={ver(mood === "sorpresa")} />
            <path d="M162 238 L178 226 L194 238 L210 226 L226 238 L238 230" style={ver(mood === "alerta")} />
            <path d="M182 236 L218 236" style={ver(mood === "dormido")} />
            <ellipse cx="218" cy="236" rx="10" ry="9" style={ver(mood === "curioso")} />
            <path d="M174 238 Q187 228 200 238 T226 238" style={ver(mood === "pensando")} />
            <path d="M170 244 Q200 230 230 244" style={ver(mood === "cansado")} />
            <path d="M174 236 L226 236" style={ver(mood === "vigilante")} />
          </g>
        </g>

        {/* Mano que saluda */}
        {mood === "saludo" && (
          <g transform="translate(352 214)" filter="url(#brillo)">
            <g className="mano" fill={color}>
              <rect x="-20" y="-36" width="40" height="40" rx="14" />
              <rect x="-19" y="-62" width="9" height="32" rx="4.5" />
              <rect x="-8" y="-68" width="9" height="38" rx="4.5" />
              <rect x="3" y="-66" width="9" height="36" rx="4.5" />
              <rect x="13" y="-58" width="8" height="28" rx="4" />
              <rect x="-34" y="-26" width="22" height="9" rx="4.5" transform="rotate(-35 -23 -21)" />
            </g>
          </g>
        )}

        {/* Notas musicales al bailar */}
        {mood === "baile" && (
          <g fill={color} filter="url(#brillo)" fontSize="40" fontWeight="700">
            <text x="40" y="70" className="nota">♪</text>
            <text x="330" y="60" className="nota nota-2">♫</text>
          </g>
        )}

        {/* Puntitos: está pensando */}
        {mood === "pensando" && (
          <g fill={color} filter="url(#brillo)">
            <circle cx="320" cy="58" r="5" className="punto" />
            <circle cx="338" cy="42" r="7" className="punto punto-2" />
            <circle cx="360" cy="24" r="9" className="punto punto-3" />
          </g>
        )}

        {/* Zzz cuando duerme */}
        {mood === "dormido" && (
          <text x="320" y="70" filter="url(#brillo)" fill={color} fontSize="34" fontWeight="700" className="zzz">
            z<tspan dx="4" dy="-14" fontSize="26">z</tspan>
            <tspan dx="4" dy="-12" fontSize="20">z</tspan>
          </text>
        )}

        {/* Foco encendido */}
        {luz && (
          <g transform="translate(200 22)" filter="url(#brillo)">
            <circle r="12" fill="#fbbf24" />
            <g stroke="#fbbf24" strokeWidth="4" strokeLinecap="round">
              <path d="M-24 0 H-18 M18 0 H24 M0 -24 V-18 M-17 -17 L-13 -13 M17 -17 L13 -13" />
            </g>
          </g>
        )}
      </g>
    </svg>
  );
}
