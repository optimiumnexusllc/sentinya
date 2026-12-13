"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Gauge, Kpi, Notice, PageHeader, Progress, Status } from "@/components/ui";

export default function InsurancePage() {
  const policies = useApi<any[]>("/insurance/policies");
  const triggers = useApi<any[]>("/insurance/triggers");
  const score = useApi<any>("/finance/score");
  const sites = useApi<any[]>("/surveillance/sites");
  const [form, setForm] = useState({ site_id: "", insurer: "", trigger_level: "red", trigger_days: 3, payout_usd: 2000, premium_usd: 100 });
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const siteName = Object.fromEntries((sites.data || []).map((s) => [s.id, s.name]));

  async function create(e: React.FormEvent) {
    e.preventDefault();
    try { await api("/insurance/policies", { method: "POST", json: { ...form, site_id: Number(form.site_id) } }); policies.reload(); setError(null); }
    catch (err: any) { setError(err.message); }
  }
  async function evaluate() {
    const r = await api<any>("/insurance/evaluate", { method: "POST" });
    setMsg(r.triggered.length ? `${r.triggered.length} déclenchement(s) transmis à l'assureur.` : "Aucun nouveau déclenchement.");
    triggers.reload(); policies.reload();
  }

  const insured = (policies.data || []).reduce((a, p) => a + p.payout_usd, 0);
  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 8" title="Assurance paramétrique et financement"
        subtitle="L'indemnisation se déclenche sur un indicateur objectif : le niveau de risque mesuré pendant un nombre de jours convenu. Sentinya calcule le déclencheur et transmet la preuve ; l'assureur partenaire paie."
        actions={<button className="btn" onClick={evaluate}>Vérifier les déclencheurs</button>} />
      {msg && <Notice>{msg}</Notice>}
      <ErrorBox error={error} />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Polices actives" value={policies.data?.length} />
        <Kpi label="Capital assuré" value={insured} suffix="USD" accent="cyan" delay={60} />
        <Kpi label="Déclenchements" value={triggers.data?.length} accent="rose" delay={120} />
        <Kpi label="Score de biosécurité" value={score.data?.score} suffix="/ 1000" accent="violet" delay={180} />
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <h2 className="h2 mb-4">Polices</h2>
          <div className="space-y-5">
            {(policies.data || []).map((p) => (
              <div key={p.id} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-4">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div><div className="text-white">{siteName[p.site_id] || `Site #${p.site_id}`}</div><div className="mono">{p.insurer} · prime {p.premium_usd} USD</div></div>
                  <div className="text-right"><div className="font-display text-xl text-white">{p.payout_usd.toLocaleString("fr-FR")} USD</div><Status value={p.status} /></div>
                </div>
                <Progress value={p.progress} tone={p.progress >= 1 ? "rose" : p.progress > 0.5 ? "amber" : "neon"} />
                <div className="mono mt-1.5">Seuil : niveau {p.trigger_level} pendant {p.trigger_days} jours · actuellement {p.current_streak_days} jour(s)</div>
              </div>
            ))}
            {!policies.data?.length && <Empty>Aucune police.</Empty>}
          </div>
        </section>
        <section className="card text-center">
          <h2 className="h2 mb-4 text-left">Score pour les prêteurs</h2>
          <Gauge value={score.data?.score || 0} max={1000} size={170} sub={`note ${score.data?.grade || "–"}`} color="url(#g-violet)" />
          <div className="mt-4 space-y-2 text-left text-sm">
            {Object.entries(score.data?.components || {}).map(([k, v]: any) => (
              <div key={k} className="flex justify-between"><span className="text-ink-400">{k}</span><span className="font-mono text-white">{v}</span></div>
            ))}
          </div>
          <p className="mt-3 text-left text-xs text-ink-400">{score.data?.note}</p>
        </section>
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <section className="card">
          <h2 className="h2 mb-3">Déclenchements</h2>
          <table className="table">
            <thead><tr><th>#</th><th>Police</th><th>Début</th><th>Jours</th><th>Montant</th><th>Statut</th></tr></thead>
            <tbody>{(triggers.data || []).map((t) => (
              <tr key={t.id}><td>{t.id}</td><td>#{t.policy_id}</td><td>{new Date(t.streak_start).toLocaleDateString("fr-FR")}</td><td>{t.days}</td>
                <td className="font-mono text-white">{t.payout_usd.toLocaleString("fr-FR")} USD</td><td><Status value={t.status} /></td></tr>
            ))}</tbody>
          </table>
          {!triggers.data?.length && <Empty>Aucun déclenchement.</Empty>}
        </section>
        <form onSubmit={create} className="card grid grid-cols-2 gap-3">
          <h2 className="h2 col-span-2">Nouvelle police</h2>
          <div className="col-span-2"><label className="block"><span className="label">Site</span><select className="input" required value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })}>
            <option value="">—</option>{(sites.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label></div>
          <div className="col-span-2"><label className="block"><span className="label">Assureur partenaire</span><input className="input" required value={form.insurer} onChange={(e) => setForm({ ...form, insurer: e.target.value })} /></label></div>
          <div><label className="block"><span className="label">Niveau de déclenchement</span><select className="input" value={form.trigger_level} onChange={(e) => setForm({ ...form, trigger_level: e.target.value })}><option value="orange">Orange</option><option value="red">Rouge</option></select></label></div>
          <div><label className="block"><span className="label">Jours consécutifs</span><input className="input" type="number" min={1} value={form.trigger_days} onChange={(e) => setForm({ ...form, trigger_days: Number(e.target.value) })} /></label></div>
          <div><label className="block"><span className="label">Indemnité (USD)</span><input className="input" type="number" value={form.payout_usd} onChange={(e) => setForm({ ...form, payout_usd: Number(e.target.value) })} /></label></div>
          <div><label className="block"><span className="label">Prime (USD)</span><input className="input" type="number" value={form.premium_usd} onChange={(e) => setForm({ ...form, premium_usd: Number(e.target.value) })} /></label></div>
          <button className="btn col-span-2">Créer la police</button>
        </form>
      </div>
    </div>
  );
}
