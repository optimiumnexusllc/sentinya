"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Stat, Status } from "@/components/ui";
import { ORG_KINDS } from "@/lib/labels";

const KIND: Record<string, string> = { alert: "Alerte sanitaire", dataset_publish: "Publication de données", license_request: "Demande de licence", analysis: "Analyse à relire", publication: "Pipeline ou agent publié" };

export default function AdminPage() {
  const [me, setMe] = useState<any>(null);
  const reviews = useApi<any[]>("/admin/reviews");
  const audit = useApi<any[]>("/admin/audit?limit=20");
  const agents = useApi<any>("/agents");
  const [stats, setStats] = useState<any>(null);
  const [orgs, setOrgs] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/auth/me").then((u: any) => {
      setMe(u);
      if (u.role === "platform_admin") {
        api("/admin/stats").then(setStats);
        api<any[]>("/admin/organizations").then(setOrgs);
      }
    });
  }, []);

  async function decide(id: number, approve: boolean) {
    const note = window.prompt(approve ? "Note de validation (facultatif)" : "Motif du refus") ?? undefined;
    try { await api(`/admin/reviews/${id}/decide`, { method: "POST", json: { approve, note } }); reviews.reload(); audit.reload(); }
    catch (e: any) { setError(e.message); }
  }

  const platform = me?.role === "platform_admin";

  return (
    <div className="space-y-6">
      <div>
        <div className="kicker mb-2">Administration</div>
        <h1 className="h1">Console d'administration</h1>
        <p className="text-sm text-ink-600">{platform ? "Équipe Sentinya : toutes les organisations." : "Validations et journal de votre organisation."}</p>
      </div>
      <ErrorBox error={error || reviews.error} />
      {stats && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Organisations" value={stats.organizations} hint={`${stats.users} utilisateurs`} />
          <Stat label="Échantillons" value={stats.samples} hint={`${stats.samples_with_consent} avec consentement`} />
          <Stat label="Analyses" value={stats.analyses} hint={`${stats.analyses_needing_review} à relire`} />
          <Stat label="Validations ouvertes" value={stats.open_reviews} hint={`${stats.alerts_pending} alerte(s) en attente`} />
          <Stat label="Alertes rouges" value={stats.alerts_red} />
          <Stat label="Jeux publiés" value={stats.datasets_published} />
          <Stat label="Exécutions d'agents" value={stats.agent_runs} hint={`${stats.agent_runs_llm} avec modèle IA`} />
          <Stat label="Sites" value={stats.sites} />
        </div>
      )}
      <section className="card">
        <h2 className="h2 mb-3">Files de validation humaine</h2>
        <table className="table">
          <thead><tr><th>Type</th><th>Objet</th><th>Détails</th><th>Créée</th><th></th></tr></thead>
          <tbody>{(reviews.data || []).map((t) => (
            <tr key={t.id}><td><Status value="open" /> <span className="ml-1">{KIND[t.kind] || t.kind}</span></td><td>{t.title}</td>
              <td className="max-w-md text-xs text-ink-600">{Object.entries(t.payload || {}).map(([k, v]) => (
                <div key={k}><span className="font-mono text-ink-500">{k}</span> : {Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v)}</div>))}</td>
              <td className="text-xs">{new Date(t.created_at).toLocaleString("fr-FR")}</td>
              <td className="space-x-1 whitespace-nowrap"><button className="btn text-xs" onClick={() => decide(t.id, true)}>Valider</button>
                <button className="btn-ghost text-xs" onClick={() => decide(t.id, false)}>Refuser</button></td></tr>
          ))}</tbody>
        </table>
        {!reviews.data?.length && <Empty>Rien à valider.</Empty>}
      </section>
      <section className="card">
        <h2 className="h2 mb-3">Agents IA {agents.data && <span className="text-sm font-normal text-ink-600">· mode {agents.data.llm_enabled ? `IA (${agents.data.model})` : "hors ligne"}</span>}</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {(agents.data?.agents || []).map((a: any) => (
            <div key={a.name} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-sm">
              <div className="font-medium">{a.title}</div>
              <div className="text-xs text-ink-600">{a.description}</div>
              <div className="mt-1 text-xs text-ink-400">Outils : {a.tools.join(", ")}</div>
              {a.guardrails.map((g: string, i: number) => <div key={i} className="text-xs text-amber-300">Garde-fou : {g}</div>)}
            </div>
          ))}
        </div>
      </section>
      {platform && (
        <section className="card">
          <h2 className="h2 mb-3">Organisations clientes</h2>
          <table className="table">
            <thead><tr><th>Nom</th><th>Pays</th><th>Type</th><th>Zone</th><th>Plan</th><th>Crédits</th><th>Hébergement</th></tr></thead>
            <tbody>{orgs.map((o) => (
              <tr key={o.id}><td>{o.name}</td><td>{o.country}</td><td>{ORG_KINDS[o.kind] || o.kind}</td><td>{o.pricing_zone}</td><td>{o.plan}</td><td>{o.analysis_credits}</td><td>{o.data_region}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}
      <section className="card">
        <h2 className="h2 mb-3">Journal d'audit</h2>
        <table className="table">
          <thead><tr><th>Date</th><th>Action</th><th>Objet</th><th>Détail</th></tr></thead>
          <tbody>{(audit.data || []).map((l) => (
            <tr key={l.id}><td className="text-xs">{new Date(l.created_at).toLocaleString("fr-FR")}</td><td>{l.action}</td>
              <td>{l.entity}{l.entity_id ? ` #${l.entity_id}` : ""}</td><td className="text-xs text-ink-600">{JSON.stringify(l.detail)}</td></tr>
          ))}</tbody>
        </table>
      </section>
    </div>
  );
}
