"use client";
import Link from "next/link";
import { useApi } from "@/components/useApi";
import { Badge, Stat, Status } from "@/components/ui";

export default function Dashboard() {
  const org = useApi<any>("/auth/organization");
  const sites = useApi<any[]>("/surveillance/sites");
  const alerts = useApi<any[]>("/surveillance/alerts");
  const analyses = useApi<any[]>("/analyses");
  const reviews = useApi<any[]>("/admin/reviews");

  const red = (sites.data || []).filter((s) => s.risk_level === "red").length;
  const orange = (sites.data || []).filter((s) => s.risk_level === "orange").length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="h1">{org.data?.name || "Tableau de bord"}</h1>
        <p className="text-sm text-ink-600">Zone tarifaire {org.data?.pricing_zone} · données hébergées : {org.data?.data_region} · {org.data?.analysis_credits} crédits d'analyse</p>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Sites suivis" value={sites.data?.length ?? "–"} hint={`${red} rouge(s), ${orange} orange(s)`} />
        <Stat label="Alertes" value={alerts.data?.length ?? "–"} hint={`${(alerts.data || []).filter((a) => a.status === "pending_review").length} à valider`} />
        <Stat label="Analyses" value={analyses.data?.length ?? "–"} hint={`${(analyses.data || []).filter((a) => a.status === "needs_review").length} à relire`} />
        <Stat label="Validations en attente" value={reviews.data?.length ?? "–"} hint="Décisions humaines requises" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Sites à surveiller</h2><Link className="text-sm text-brand-600" href="/surveillance">Tout voir</Link></div>
          <table className="table"><tbody>
            {(sites.data || []).slice(0, 6).map((s) => (
              <tr key={s.id}><td>{s.name}</td><td className="text-ink-600">{s.species}</td><td><Badge level={s.risk_level} /></td><td className="text-right">{s.risk_score}/100</td></tr>
            ))}
          </tbody></table>
        </section>
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Dernières alertes</h2><Link className="text-sm text-brand-600" href="/surveillance">Gérer</Link></div>
          <ul className="space-y-2">
            {(alerts.data || []).slice(0, 5).map((a) => (
              <li key={a.id} className="flex items-start justify-between gap-3 text-sm">
                <span><Badge level={a.level} /> <span className="ml-1">{a.title}</span></span><Status value={a.status} />
              </li>
            ))}
            {!alerts.data?.length && <li className="text-sm text-ink-400">Aucune alerte.</li>}
          </ul>
        </section>
      </div>
      <section className="card">
        <h2 className="h2 mb-2">Demander à l'assistant</h2>
        <p className="mb-3 text-sm text-ink-600">Posez une question en langage courant : « Quel est le risque de mes élevages ? », « Propose les meilleurs accouplements pour mes chèvres ».</p>
        <Link href="/agent" className="btn">Ouvrir l'assistant IA</Link>
      </section>
    </div>
  );
}
