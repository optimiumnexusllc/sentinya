"use client";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Badge, Kpi, Notice, PageHeader } from "@/components/ui";

function NetworkMap({ cells, mySites }: { cells: any[]; mySites: any[] }) {
  const pts = [...cells.map((c) => c.cell.center), ...mySites.filter((s) => s.latitude != null).map((s) => [s.latitude, s.longitude])];
  if (!pts.length) return <div className="mono py-16 text-center">Aucun signal à afficher</div>;
  const lats = pts.map((p) => p[0]), lons = pts.map((p) => p[1]);
  const [la0, la1, lo0, lo1] = [Math.min(...lats) - 2, Math.max(...lats) + 2, Math.min(...lons) - 2, Math.max(...lons) + 2];
  const X = (lon: number) => ((lon - lo0) / (lo1 - lo0)) * 600, Y = (lat: number) => 340 - ((lat - la0) / (la1 - la0)) * 340;
  return (
    <svg viewBox="0 0 600 340" className="h-full w-full">
      {Array.from({ length: Math.ceil(lo1 - lo0) }, (_, i) => <line key={`v${i}`} x1={X(Math.floor(lo0) + i)} x2={X(Math.floor(lo0) + i)} y1="0" y2="340" stroke="rgba(255,255,255,.04)" />)}
      {Array.from({ length: Math.ceil(la1 - la0) }, (_, i) => <line key={`h${i}`} y1={Y(Math.floor(la0) + i)} y2={Y(Math.floor(la0) + i)} x1="0" x2="600" stroke="rgba(255,255,255,.04)" />)}
      {cells.map((c, i) => {
        const x = X(c.cell.west), y = Y(c.cell.north), w = X(c.cell.east) - x, h = Y(c.cell.south) - y;
        const col = c.level === "alert" ? "#fb7185" : "#fbbf24";
        return (
          <g key={i}>
            <rect x={x} y={y} width={w} height={h} fill={col} fillOpacity=".12" stroke={col} strokeOpacity=".6" rx="6" />
            <circle cx={x + w / 2} cy={y + h / 2} r="18" fill={col} opacity=".2" className="animate-pulse" />
            <text x={x} y={y + h + 14} fill="#fde2e7" fontSize="10">{c.target}</text>
            <text x={x} y={y + h + 27} fill="#8190a8" fontSize="9">{c.n_sites} sites · {c.n_organizations} organisations</text>
          </g>
        );
      })}
      {mySites.filter((s) => s.latitude != null).map((s) => (
        <g key={s.id}><circle cx={X(s.longitude)} cy={Y(s.latitude)} r="5" fill="#2cf2c0" /><circle cx={X(s.longitude)} cy={Y(s.latitude)} r="11" fill="none" stroke="#2cf2c0" strokeOpacity=".5" />
          <text x={X(s.longitude) + 9} y={Y(s.latitude) + 3} fill="#2cf2c0" fontSize="9">{s.name}</text></g>
      ))}
    </svg>
  );
}

export default function OneHealthPage() {
  const consent = useApi<any>("/onehealth/consent");
  const regions = useApi<any>("/onehealth/regions?days=90");
  const sites = useApi<any[]>("/surveillance/sites");
  const cells = regions.data?.cells || [];

  async function toggle() {
    await api("/onehealth/consent", { method: "PATCH", json: { share_signals: !consent.data?.share_signals } });
    consent.reload(); regions.reload();
  }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 3" title="Réseau d'alerte précoce One Health"
        subtitle="Les signaux anonymisés des élevages, de la faune et de l'environnement sont regroupés par zone. Une zone n'est visible que si elle réunit au moins 3 sites de 2 organisations différentes."
        actions={<button className={consent.data?.share_signals ? "btn-ghost" : "btn"} onClick={toggle}>
          {consent.data?.share_signals ? "Partage actif · désactiver" : "Rejoindre le réseau"}</button>} />
      {regions.data?.locked && <Notice tone="amber">{regions.data.message}</Notice>}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Zones en alerte" value={cells.filter((c: any) => c.level === "alert").length} accent="rose" />
        <Kpi label="Zones en veille" value={cells.filter((c: any) => c.level === "watch").length} accent="amber" delay={60} />
        <Kpi label="Groupes masqués (k-anonymat)" value={regions.data?.suppressed_groups} accent="violet" delay={120} />
        <Kpi label="Fenêtre d'observation" value={90} suffix="jours" accent="cyan" delay={180} />
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.6fr_1fr]">
        <section className="card">
          <h2 className="h2 mb-3">Carte régionale</h2>
          <div className="h-[360px] rounded-xl border border-white/[0.05] bg-void-900/70"><NetworkMap cells={cells} mySites={sites.data || []} /></div>
          <p className="mono mt-2">Cellules de 1° · vos sites en vert · aucune coordonnée exacte d&apos;un autre membre n&apos;est publiée</p>
        </section>
        <section className="card">
          <h2 className="h2 mb-3">Signaux</h2>
          <div className="space-y-3">
            {cells.map((c: any, i: number) => (
              <div key={i} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3 text-sm">
                <div className="flex items-center justify-between"><Badge level={c.level} />{c.notifiable && <span className="chip text-rose-200">réglementé</span>}</div>
                <div className="mt-2 font-medium text-white">{c.target}</div>
                <div className="mono mt-1">{c.n_sites} sites · {c.n_organizations} organisations · {c.domains.join(" + ")} · confiance {Math.round(c.mean_confidence * 100)} %</div>
              </div>
            ))}
            {!cells.length && <p className="mono">Aucun signal publiable.</p>}
          </div>
        </section>
      </div>
    </div>
  );
}
