"use client";
import { useEffect, useRef, useState } from "react";

const LEVEL: Record<string, [string, string]> = {
  green: ["Faible", "border-emerald-400/30 bg-emerald-400/10 text-emerald-300"],
  orange: ["Modéré", "border-amber-400/30 bg-amber-400/10 text-amber-300"],
  red: ["Élevé", "border-rose-400/40 bg-rose-500/15 text-rose-300"],
  watch: ["Veille", "border-amber-400/30 bg-amber-400/10 text-amber-300"],
  alert: ["Alerte", "border-rose-400/40 bg-rose-500/15 text-rose-300"],
};

export function Badge({ level }: { level: string }) {
  const [label, cls] = LEVEL[level] || [level, "border-white/10 bg-white/5 text-ink-200"];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium ${cls}`}>
      <span className="relative flex h-1.5 w-1.5">
        {(level === "red" || level === "alert") && <span className="absolute inline-flex h-full w-full rounded-full bg-current animate-pulse-ring" />}
        <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
      </span>
      {label}
    </span>
  );
}

const STATUS: Record<string, [string, string]> = {
  completed: ["Terminé", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  confirmed: ["Confirmée", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  published: ["Publié", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  approved: ["Approuvé", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  signed: ["Signée", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  paid: ["Payé", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  active: ["Active", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  queued: ["En file", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  running: ["En cours", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  sent_to_insurer: ["Transmis à l'assureur", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  needs_review: ["À relire", "text-amber-300 border-amber-400/30 bg-amber-400/10"],
  pending_review: ["À valider", "text-amber-300 border-amber-400/30 bg-amber-400/10"],
  pending: ["En attente", "text-amber-300 border-amber-400/30 bg-amber-400/10"],
  succeeded: ["Réglé", "text-emerald-300 border-emerald-400/30 bg-emerald-400/10"],
  processing: ["En cours", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  cancelled: ["Annulé", "text-ink-400 border-white/10 bg-white/[0.03]"],
  open: ["Ouverte", "text-amber-300 border-amber-400/30 bg-amber-400/10"],
  draft: ["Brouillon", "text-ink-200 border-white/10 bg-white/5"],
  failed: ["Échec", "text-rose-300 border-rose-400/30 bg-rose-500/10"],
  rejected: ["Refusé", "text-rose-300 border-rose-400/30 bg-rose-500/10"],
  dismissed: ["Écartée", "text-ink-400 border-white/10 bg-white/5"],
  sequenced: ["Séquencé", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  registered: ["Enregistré", "text-ink-200 border-white/10 bg-white/5"],
  collected: ["Prélevé", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  acknowledged: ["Prise en charge", "text-sky-300 border-sky-400/30 bg-sky-400/10"],
  closed: ["Clôturée", "text-ink-400 border-white/10 bg-white/5"],
  revoked: ["Révoqué", "text-rose-300 border-rose-400/30 bg-rose-500/10"],
  expired: ["Expiré", "text-ink-400 border-white/10 bg-white/5"],
  suspended: ["Suspendu", "text-rose-300 border-rose-400/30 bg-rose-500/10"],
};

export function Status({ value }: { value: string }) {
  const [label, cls] = STATUS[value] || [value, "text-ink-200 border-white/10 bg-white/5"];
  return <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${cls}`}>{label}</span>;
}

export function useCountUp(target: number, duration = 900) {
  const [v, setV] = useState(0);
  const from = useRef(0);
  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setV(target);  // pas d'animation pour qui l'a demandé
      from.current = target;
      return;
    }
    const start = performance.now();
    const a = from.current;
    let raf = 0;
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / duration);
      const e = 1 - Math.pow(1 - p, 3);
      setV(a + (target - a) * e);
      if (p < 1) raf = requestAnimationFrame(tick);
      else from.current = target;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return v;
}

export function Kpi({ label, value, suffix, hint, decimals = 0, accent = "neon", delay = 0 }:
  { label: string; value: number | null | undefined; suffix?: string; hint?: string; decimals?: number; accent?: "neon" | "violet" | "cyan" | "rose" | "amber"; delay?: number }) {
  const n = useCountUp(Number(value || 0));
  const bar: Record<string, string> = {
    neon: "from-neon to-cyan-glow", violet: "from-violet-glow to-fuchsia-400", cyan: "from-cyan-glow to-sky-500",
    rose: "from-rose-400 to-orange-400", amber: "from-amber-300 to-orange-400",
  };
  return (
    <div className="card overflow-hidden" style={{ animationDelay: `${delay}ms` }}>
      <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${bar[accent]} opacity-80`} />
      <div className="label">{label}</div>
      <div className="font-display text-3xl font-semibold tracking-tight text-white">
        {value === null || value === undefined ? "–" : n.toLocaleString("fr-FR", { maximumFractionDigits: decimals, minimumFractionDigits: decimals })}
        {suffix && <span className="ml-1 text-base text-ink-400">{suffix}</span>}
      </div>
      {hint && <div className="mt-1 text-xs text-ink-400">{hint}</div>}
    </div>
  );
}

export function Stat(props: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="card">
      <div className="label">{props.label}</div>
      <div className="font-display text-2xl font-semibold text-white">{props.value}</div>
      {props.hint && <div className="mt-1 text-xs text-ink-400">{props.hint}</div>}
    </div>
  );
}

export function Gauge({ value, max = 100, label, sub, size = 132, color = "url(#g-neon)" }:
  { value: number; max?: number; label?: string; sub?: string; size?: number; color?: string }) {
  const r = 52, c = 2 * Math.PI * r;
  const v = useCountUp(value);
  const pct = Math.max(0, Math.min(1, v / max));
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
        <defs>
          <linearGradient id="g-neon" x1="0" x2="1"><stop offset="0" stopColor="#2cf2c0" /><stop offset="1" stopColor="#38bdf8" /></linearGradient>
          <linearGradient id="g-violet" x1="0" x2="1"><stop offset="0" stopColor="#8b5cf6" /><stop offset="1" stopColor="#ec4899" /></linearGradient>
          <linearGradient id="g-amber" x1="0" x2="1"><stop offset="0" stopColor="#fbbf24" /><stop offset="1" stopColor="#f97316" /></linearGradient>
        </defs>
        <circle cx="60" cy="60" r={r} fill="none" stroke="rgba(255,255,255,.07)" strokeWidth="10" />
        <circle cx="60" cy="60" r={r} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)} style={{ filter: "drop-shadow(0 0 6px rgba(44,242,192,.5))" }} />
      </svg>
      <div className="absolute text-center">
        <div className="font-display text-2xl font-semibold text-white">{label ?? Math.round(v)}</div>
        {sub && <div className="text-[10px] uppercase tracking-widest text-ink-400">{sub}</div>}
      </div>
    </div>
  );
}

export function Progress({ value, tone = "neon" }: { value: number; tone?: "neon" | "amber" | "rose" }) {
  const g = { neon: "from-neon to-cyan-glow", amber: "from-amber-300 to-orange-400", rose: "from-rose-400 to-fuchsia-500" }[tone];
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
      <div className={`h-full rounded-full bg-gradient-to-r ${g} shadow-glow transition-all duration-1000`} style={{ width: `${Math.max(2, Math.min(100, value * 100))}%` }} />
    </div>
  );
}

export function Sparkline({ points, width = 220, height = 56, max = 100, fluid = false }: { points: number[]; width?: number; height?: number; max?: number; fluid?: boolean }) {
  if (points.length < 2) return <div className="mono">Historique insuffisant</div>;
  const step = width / (points.length - 1);
  const xy = points.map((p, i) => [i * step, height - (Math.min(p, max) / max) * (height - 6) - 3]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const id = `sp-${points.length}-${Math.round(points[0])}`;
  return (
    <svg width={fluid ? "100%" : width} height={height} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio={fluid ? "none" : undefined}>
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#2cf2c0" stopOpacity=".35" /><stop offset="1" stopColor="#2cf2c0" stopOpacity="0" /></linearGradient>
      </defs>
      <path d={`${line} L${width},${height} L0,${height} Z`} fill={`url(#${id})`} />
      <path d={line} fill="none" stroke="#2cf2c0" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" strokeDasharray="600" strokeDashoffset="600" className="animate-dash" />
      <circle cx={xy[xy.length - 1][0]} cy={xy[xy.length - 1][1]} r="3.5" fill="#2cf2c0" />
    </svg>
  );
}

export function PageHeader({ kicker, title, subtitle, actions }: { kicker?: string; title: string; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4 animate-fade-up">
      <div>
        {kicker && <div className="kicker mb-2">{kicker}</div>}
        <h1 className="h1">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-3xl text-sm text-ink-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Live({ label = "En direct" }: { label?: string }) {
  return (
    <span className="chip">
      <span className="relative flex h-2 w-2"><span className="absolute h-full w-full rounded-full bg-neon animate-pulse-ring" /><span className="relative h-2 w-2 rounded-full bg-neon" /></span>
      {label}
    </span>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <p className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</p> : null;
}

export function Notice({ children, tone = "neon" }: { children: React.ReactNode; tone?: "neon" | "amber" }) {
  const c = tone === "neon" ? "border-neon/30 bg-neon/10 text-emerald-100" : "border-amber-400/30 bg-amber-400/10 text-amber-100";
  return <p className={`rounded-xl border p-3 text-sm ${c}`}>{children}</p>;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="py-8 text-center text-sm text-ink-600">{children}</p>;
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return (
    <div className="inline-flex rounded-xl border border-white/10 bg-white/[0.03] p-1">
      {items.map(([k, l]) => (
        <button key={k} onClick={() => onChange(k)}
          className={`rounded-lg px-3 py-1.5 text-sm transition ${value === k ? "bg-gradient-to-r from-neon/20 to-cyan-glow/20 text-white shadow-glow" : "text-ink-400 hover:text-white"}`}>
          {l}
        </button>
      ))}
    </div>
  );
}
