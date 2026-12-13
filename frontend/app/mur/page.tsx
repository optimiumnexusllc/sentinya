"use client";
/** Écran mural pour une salle de veille : plein écran, actualisation automatique, lisible de loin. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, getToken } from "@/lib/api";
import { Logo } from "@/components/icons";
import { SiteMap } from "@/components/SiteMap";
import { Badge, Sparkline } from "@/components/ui";
import { fmtDateTime, species } from "@/lib/labels";

export default function WallPage() {
  const [ov, setOv] = useState<any>(null);
  const [now, setNow] = useState("");
  const [stale, setStale] = useState(false);

  useEffect(() => {
    if (!getToken()) { window.location.href = "/login?next=/mur"; return; }
    const load = () => api("/surveillance/overview?days=30").then((d) => { setOv(d); setStale(false); }).catch(() => setStale(true));
    load();
    const a = setInterval(load, 20000);
    const b = setInterval(() => setNow(new Date().toLocaleString("fr-FR", { weekday: "long", hour: "2-digit", minute: "2-digit", second: "2-digit" })), 1000);
    return () => { clearInterval(a); clearInterval(b); };
  }, []);

  const k = ov?.kpis || {};
  const open = (ov?.alerts || []).filter((a: any) => ["pending_review", "acknowledged", "confirmed"].includes(a.status));
  return (
    <div className="flex min-h-screen flex-col gap-5 p-6">
      <header className="flex items-center justify-between">
        <div className="flex items-center gap-4"><Logo className="h-12 w-12" /><div><div className="font-display text-3xl font-semibold text-white">Veille sanitaire</div>
          <div className="kicker">Sentinya · actualisation toutes les 20 s</div></div></div>
        <div className="flex items-center gap-4">
          {stale && <span className="chip text-amber-200">Connexion perdue : dernières données affichées</span>}
          <span className="font-mono text-lg text-ink-200">{now}</span>
          <Link href="/surveillance" className="btn-ghost">Quitter</Link>
        </div>
      </header>
      <div className="grid grid-cols-5 gap-4">
        {[["Sites suivis", k.sites, "text-white"], ["Risque élevé", k.sites_red, "text-rose-300"], ["Risque modéré", k.sites_orange, "text-amber-300"],
          ["Alertes ouvertes", k.alerts_open, "text-amber-300"], ["Réglementées", k.notifiable_open, "text-rose-300"]].map(([l, v, c]) => (
          <div key={l as string} className="card text-center"><div className="label">{l}</div><div className={`font-display text-6xl font-semibold ${c}`}>{v ?? "—"}</div></div>
        ))}
      </div>
      <div className="grid grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] gap-5">
        <div className="card"><SiteMap sites={ov?.sites || []} height={420} className="h-[50vh] w-full" /></div>
        <div className="card h-[calc(50vh+40px)] space-y-3 overflow-hidden">
          <div className="label">Alertes ouvertes</div>
          {open.length === 0 && <div className="text-xl text-emerald-300">Aucune alerte ouverte</div>}
          {open.slice(0, 7).map((a: any) => (
            <div key={a.id} className={`rounded-2xl border p-4 ${a.level === "red" ? "border-rose-400/40 bg-rose-500/10" : "border-amber-400/30 bg-amber-400/5"}`}>
              <div className="flex items-center justify-between gap-2"><Badge level={a.level} /><span className="mono">{fmtDateTime(a.created_at)}</span></div>
              <div className="mt-1.5 text-lg font-medium text-white">{a.title}</div>
              <div className="text-sm text-ink-400">{a.site}{a.notifiable ? " · maladie réglementée" : ""}</div>
            </div>))}
        </div>
      </div>
      <div className="grid grid-cols-4 gap-4">
        {(ov?.sites || []).slice(0, 4).map((s: any) => (
          <div key={s.id} className="card"><div className="flex items-center justify-between"><div><div className="text-white">{s.name}</div><div className="mono">{species(s.species)}</div></div><Badge level={s.risk_level} /></div>
            <div className="mt-2"><Sparkline points={s.history.map((h: any) => h.score)} width={300} height={54} fluid /></div></div>))}
      </div>
    </div>
  );
}
