"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Badge, Empty, ErrorBox, Status } from "@/components/ui";

export default function SurveillancePage() {
  const sites = useApi<any[]>("/surveillance/sites");
  const alerts = useApi<any[]>("/surveillance/alerts");
  const [form, setForm] = useState({ name: "", species: "poultry", site_type: "farm", latitude: "", longitude: "", country: "FR" });
  const [risk, setRisk] = useState<any | null>(null);
  const [plan, setPlan] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/surveillance/sites", { method: "POST", json: { ...form, latitude: form.latitude ? Number(form.latitude) : null, longitude: form.longitude ? Number(form.longitude) : null } });
      setForm({ ...form, name: "" });
      sites.reload();
    } catch (err: any) { setError(err.message); }
  }

  async function report(siteId: number, key: string, value: any) {
    await api(`/surveillance/sites/${siteId}/context`, { method: "PATCH", json: { [key]: value } });
    sites.reload();
  }

  return (
    <div className="space-y-6">
      <div><div className="kicker mb-2">Santé animale</div><h1 className="h1">Surveillance des élevages</h1><p className="mt-1.5 text-sm text-ink-400">Score de risque par site, alertes et conduite à tenir ; les maladies réglementées passent toujours par un vétérinaire.</p></div>
      <ErrorBox error={error} />
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card lg:col-span-2">
          <h2 className="h2 mb-3">Sites</h2>
          <table className="table">
            <thead><tr><th>Site</th><th>Espèce</th><th>Risque</th><th>Score</th><th>Signalements</th></tr></thead>
            <tbody>
              {(sites.data || []).map((s) => (
                <tr key={s.id}>
                  <td><button className="font-medium text-neon hover:underline" onClick={async () => setRisk(await api(`/surveillance/sites/${s.id}/risk`))}>{s.name}</button></td>
                  <td>{s.species}</td><td><Badge level={s.risk_level} /></td><td>{s.risk_score}/100</td>
                  <td className="space-x-1">
                    <button className="btn-ghost text-xs" onClick={() => report(s.id, "mortality_reported", !s.context?.mortality_reported)}>{s.context?.mortality_reported ? "✓ " : ""}Mortalité</button>
                    <button className="btn-ghost text-xs" onClick={() => report(s.id, "nearby_outbreak", !s.context?.nearby_outbreak)}>{s.context?.nearby_outbreak ? "✓ " : ""}Foyer proche</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!sites.data?.length && <Empty>Aucun site.</Empty>}
        </section>
        <form onSubmit={create} className="card space-y-3">
          <h2 className="h2">Ajouter un site</h2>
          <input className="input" placeholder="Nom" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <select className="input" value={form.species} onChange={(e) => setForm({ ...form, species: e.target.value })}>
            {["poultry", "shrimp", "fish", "pig", "cattle", "goat", "sheep"].map((s) => <option key={s}>{s}</option>)}
          </select>
          <div className="grid grid-cols-3 gap-2">
            <input className="input" placeholder="Lat." value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} />
            <input className="input" placeholder="Long." value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} />
            <input className="input" placeholder="Pays" maxLength={2} value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} />
          </div>
          <button className="btn w-full">Ajouter</button>
          <button type="button" className="btn-ghost w-full" onClick={async () => setPlan(await api("/surveillance/sampling-plan", { method: "POST", json: { species: form.species } }))}>
            Proposer un plan de prélèvement
          </button>
        </form>
      </div>
      {risk && (
        <section className="card">
          <h2 className="h2 mb-2">Analyse du risque <Badge level={risk.level} /> {risk.score}/100</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">{risk.drivers.map((d: string, i: number) => <li key={i}>{d}</li>)}</ul>
          <h3 className="mt-3 text-sm font-semibold">Conduite à tenir</h3>
          <ul className="list-disc space-y-1 pl-5 text-sm">{risk.recommendations.map((d: string, i: number) => <li key={i}>{d}</li>)}</ul>
        </section>
      )}
      {plan && (
        <section className="card text-sm">
          <h2 className="h2 mb-2">Plan de prélèvement ({plan.species})</h2>
          <p>Matrices : {plan.matrices.join(", ")} · {plan.sampling_points} points · {plan.samples_per_week} série(s)/semaine</p>
          <ul className="mt-2 list-disc pl-5">{plan.notes.map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>
        </section>
      )}
      <section className="card">
        <h2 className="h2 mb-3">Alertes</h2>
        <table className="table">
          <thead><tr><th>Niveau</th><th>Alerte</th><th>Statut</th><th>Recommandations</th></tr></thead>
          <tbody>{(alerts.data || []).map((a) => (
            <tr key={a.id}><td><Badge level={a.level} /></td><td>{a.title}{a.notifiable && <div className="text-xs text-rose-300">Maladie réglementée suspectée : confirmation par laboratoire agréé</div>}</td>
              <td><Status value={a.status} /></td><td className="text-xs text-ink-600">{a.recommendations?.[0]}</td></tr>
          ))}</tbody>
        </table>
        {!alerts.data?.length && <Empty>Aucune alerte.</Empty>}
      </section>
    </div>
  );
}
