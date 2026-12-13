"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Badge, Gauge, Kpi, Live, PageHeader, Progress, Sparkline, Status } from "@/components/ui";
import { species } from "@/lib/labels";

const DOT: Record<string, string> = { green: "#34d399", orange: "#fbbf24", red: "#fb7185" };

function RiskRadar({ sites }: { sites: any[] }) {
  const pts = sites.filter((s) => s.latitude != null && s.longitude != null);
  if (!pts.length) return <div className="mono py-10 text-center">Aucun site géolocalisé</div>;
  const lats = pts.map((s) => s.latitude), lons = pts.map((s) => s.longitude);
  const [la0, la1, lo0, lo1] = [Math.min(...lats) - 0.6, Math.max(...lats) + 0.6, Math.min(...lons) - 0.6, Math.max(...lons) + 0.6];
  const X = (lon: number) => 20 + ((lon - lo0) / (lo1 - lo0)) * 260, Y = (lat: number) => 200 - ((lat - la0) / (la1 - la0)) * 180;
  return (
    <svg viewBox="0 0 300 220" className="h-full w-full">
      <defs>
        <radialGradient id="rg"><stop offset="0" stopColor="#2cf2c0" stopOpacity=".18" /><stop offset="1" stopColor="#2cf2c0" stopOpacity="0" /></radialGradient>
        <linearGradient id="sweep" x1="0" x2="1"><stop offset="0" stopColor="#2cf2c0" stopOpacity="0" /><stop offset="1" stopColor="#2cf2c0" stopOpacity=".35" /></linearGradient>
      </defs>
      {[30, 60, 90].map((r) => <circle key={r} cx="150" cy="110" r={r} fill="none" stroke="rgba(255,255,255,.06)" />)}
      <line x1="150" y1="10" x2="150" y2="210" stroke="rgba(255,255,255,.05)" /><line x1="20" y1="110" x2="280" y2="110" stroke="rgba(255,255,255,.05)" />
      <circle cx="150" cy="110" r="100" fill="url(#rg)" />
      <g style={{ transformOrigin: "150px 110px" }} className="animate-sweep"><path d="M150 110 L250 110 A100 100 0 0 0 220 40 Z" fill="url(#sweep)" /></g>
      {pts.map((s) => (
        <g key={s.id}>
          <circle cx={X(s.longitude)} cy={Y(s.latitude)} r="10" fill={DOT[s.risk_level]} opacity=".18" className="animate-pulse" />
          <circle cx={X(s.longitude)} cy={Y(s.latitude)} r="4" fill={DOT[s.risk_level]} />
          <text x={X(s.longitude) + 8} y={Y(s.latitude) - 7} fill="#c4cfe2" fontSize="9">{s.name}</text>
        </g>
      ))}
    </svg>
  );
}

export default function Dashboard() {
  const org = useApi<any>("/auth/organization");
  const sites = useApi<any[]>("/surveillance/sites");
  const alerts = useApi<any[]>("/surveillance/alerts");
  const analyses = useApi<any[]>("/analyses");
  const reviews = useApi<any[]>("/admin/reviews");
  const finance = useApi<any>("/finance/score");
  const policies = useApi<any[]>("/insurance/policies");
  const net = useApi<any>("/onehealth/nearby");
  const [history, setHistory] = useState<number[]>([]);

  const list = sites.data || [];
  const top = list[0];
  useEffect(() => {
    if (top) api<any[]>(`/surveillance/sites/${top.id}/history`).then((h) => setHistory(h.map((x) => x.score))).catch(() => {});
  }, [top?.id]);

  const red = list.filter((s) => s.risk_level === "red").length;
  const orange = list.filter((s) => s.risk_level === "orange").length;
  const signals = (net.data?.sites || []).flatMap((s: any) => s.signals || []);

  return (
    <div className="space-y-6">
      <PageHeader kicker="Centre de commande" title={org.data?.name || "Tableau de bord"}
        subtitle={<>Zone tarifaire {org.data?.pricing_zone} · données hébergées en région « {org.data?.data_region} » · {org.data?.analysis_credits} crédits d&apos;analyse</>}
        actions={<><Live /><Link href="/agent" className="btn">Demander à l&apos;assistant</Link></>} />

      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Sites suivis" value={list.length} hint={`${red} rouge · ${orange} orange`} />
        <Kpi label="Alertes actives" value={(alerts.data || []).filter((a) => a.status !== "dismissed").length} accent="rose" delay={60}
          hint={`${(alerts.data || []).filter((a) => a.status === "pending_review").length} à valider`} />
        <Kpi label="Analyses" value={analyses.data?.length} accent="cyan" delay={120} hint={`${(analyses.data || []).filter((a) => a.status === "queued").length} en file`} />
        <Kpi label="Décisions humaines" value={reviews.data?.length} accent="violet" delay={180} hint="en attente" />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <div className="mb-2 flex items-center justify-between"><h2 className="h2">Radar des sites</h2><Link className="text-sm text-neon" href="/surveillance">Surveillance →</Link></div>
          <div className="grid gap-4 md:grid-cols-[1.3fr_1fr]">
            <div className="h-64 rounded-xl border border-white/[0.05] bg-void-900/60"><RiskRadar sites={list} /></div>
            <div className="space-y-2">
              {list.slice(0, 5).map((s) => (
                <div key={s.id} className="flex items-center justify-between rounded-xl border border-white/[0.05] bg-white/[0.02] px-3 py-2 text-sm">
                  <div><div className="text-white">{s.name}</div><div className="mono">{species(s.species)}</div></div>
                  <div className="text-right"><Badge level={s.risk_level} /><div className="mono mt-1">{s.risk_score}/100</div></div>
                </div>
              ))}
              {top && <div className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3">
                <div className="label">Tendance · {top.name}</div><Sparkline points={history} width={240} />
              </div>}
            </div>
          </div>
        </section>
        <section className="card">
          <h2 className="h2 mb-3">Score de biosécurité</h2>
          <div className="flex items-center gap-4">
            <Gauge value={finance.data?.score || 0} max={1000} sub={`note ${finance.data?.grade || "–"}`} />
            <div className="space-y-2 text-xs">
              {Object.entries(finance.data?.components || {}).map(([k, v]: any) => <div key={k}><div className="text-ink-400">{k}</div><div className="font-mono text-white">{v}</div></div>)}
            </div>
          </div>
          <p className="mt-3 text-xs text-ink-400">Partageable avec un prêteur, à votre demande, pour financer votre élevage.</p>
        </section>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Alertes</h2><Link className="text-sm text-neon" href="/declarations">Déclarations →</Link></div>
          <ul className="space-y-2.5">
            {(alerts.data || []).slice(0, 4).map((a) => (
              <li key={a.id} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3 text-sm">
                <div className="flex items-center justify-between gap-2"><Badge level={a.level} /><Status value={a.status} /></div>
                <div className="mt-1.5 text-ink-200">{a.title}</div>
              </li>
            ))}
            {!alerts.data?.length && <li className="mono">Aucune alerte.</li>}
          </ul>
        </section>
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Réseau One Health</h2><Link className="text-sm text-neon" href="/onehealth">Carte →</Link></div>
          {net.data?.locked ? <p className="text-sm text-ink-400">Activez le partage anonymisé pour recevoir les signaux de votre région.</p> : (
            <ul className="space-y-2.5">
              {signals.slice(0, 4).map((c: any, i: number) => (
                <li key={i} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3 text-sm">
                  <div className="flex items-center justify-between"><Badge level={c.level} /><span className="mono">{c.n_sites} sites · {c.n_organizations} org.</span></div>
                  <div className="mt-1.5 text-ink-200">{c.target}</div>
                  <div className="mono mt-1">{c.same_cell ? "Dans votre zone" : "Zone voisine"} · {c.domains.join(" + ")}</div>
                </li>
              ))}
              {!signals.length && <li className="mono">Aucun signal autour de vos sites.</li>}
            </ul>
          )}
        </section>
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Assurance paramétrique</h2><Link className="text-sm text-neon" href="/insurance">Détails →</Link></div>
          <div className="space-y-4">
            {(policies.data || []).map((p) => (
              <div key={p.id}>
                <div className="mb-1 flex justify-between text-sm"><span className="text-ink-200">Site #{p.site_id} · seuil {p.trigger_level} {p.trigger_days} j</span><span className="font-mono text-white">{p.payout_usd.toLocaleString("fr-FR")} $</span></div>
                <Progress value={p.progress} tone={p.progress >= 1 ? "rose" : "neon"} />
                <div className="mono mt-1">{p.current_streak_days} / {p.trigger_days} jours</div>
              </div>
            ))}
            {!policies.data?.length && <p className="mono">Aucune police.</p>}
          </div>
        </section>
      </div>
    </div>
  );
}
