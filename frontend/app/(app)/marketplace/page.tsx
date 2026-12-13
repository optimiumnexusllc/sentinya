"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Kpi, Notice, PageHeader, Status, Tabs } from "@/components/ui";
import { analysisKind } from "@/lib/labels";

const EMPTY = { item_type: "pipeline", key: "", name: "", kind: "amr", version: "1.0.0", description: "", source_url: "https://github.com/",
  platforms: "nanopore", tools: "sampling_plan,list_alerts", instructions: "", price_per_run_usd: 2 };

export default function MarketplacePage() {
  const cat = useApi<any>("/marketplace");
  const mine = useApi<any[]>("/marketplace/mine");
  const samples = useApi<any[]>("/samples");
  const [tab, setTab] = useState<"catalog" | "publish" | "mine">("catalog");
  const [form, setForm] = useState<any>(EMPTY);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function install(id: number) {
    try { await api(`/marketplace/${id}/install`, { method: "POST" }); cat.reload(); setMsg("Installé."); } catch (e: any) { setError(e.message); }
  }
  async function run(id: number) {
    const sid = samples.data?.[0]?.id;
    if (!sid) return setError("Créez d'abord un échantillon.");
    try { const r = await api<any>(`/marketplace/${id}/run`, { method: "POST", json: { sample_id: sid } }); setMsg(`Analyse #${r.analysis_id} mise en file (${r.price_usd} USD).`); mine.reload(); }
    catch (e: any) { setError(e.message); }
  }
  async function publish(e: React.FormEvent) {
    e.preventDefault();
    const body = { ...form, platforms: form.item_type === "pipeline" ? form.platforms.split(",").map((x: string) => x.trim()) : [],
      tools: form.item_type === "agent" ? form.tools.split(",").map((x: string) => x.trim()) : [],
      source_url: form.item_type === "pipeline" ? form.source_url : null, price_per_run_usd: Number(form.price_per_run_usd) };
    try { await api("/marketplace/publications", { method: "POST", json: body }); setMsg("Publication envoyée pour validation."); setForm(EMPTY); mine.reload(); setError(null); }
    catch (err: any) { setError(err.message); }
  }

  const community = cat.data?.community || [];
  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 9" title="Place de marché de pipelines et d'agents"
        subtitle="Laboratoires et fabricants de kits publient leurs analyses validées et des agents spécialisés. L'équipe Sentinya valide chaque publication ; les éditeurs sont rémunérés à chaque exécution."
        actions={<Tabs value={tab} onChange={setTab} items={[["catalog", "Catalogue"], ["publish", "Publier"], ["mine", "Mes publications"]]} />} />
      {msg && <Notice>{msg}</Notice>}
      <ErrorBox error={error} />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Pipelines intégrés" value={cat.data?.builtin?.length} />
        <Kpi label="Publications communautaires" value={community.length} accent="violet" delay={60} />
        <Kpi label="Installées" value={community.filter((c: any) => c.installed).length} accent="cyan" delay={120} />
        <Kpi label="Part éditeur" value={70} suffix="%" accent="amber" delay={180} />
      </div>
      {tab === "catalog" && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {community.map((p: any) => (
            <div key={p.id} className="card flex flex-col">
              <div className="flex items-center justify-between"><span className="chip">{p.item_type === "agent" ? "Agent" : "Pipeline"} · {analysisKind(p.kind)}</span><span className="mono">v{p.version}</span></div>
              <div className="mt-3 font-display text-lg font-semibold text-white">{p.name}</div>
              <p className="mt-1 flex-1 text-sm text-ink-400">{p.description}</p>
              {p.sensitivity != null && <div className="mono mt-2">sensibilité {Math.round(p.sensitivity * 100)} % · spécificité {Math.round(p.specificity * 100)} % · {p.n_reference} réf.</div>}
              {p.tools?.length > 0 && <div className="mono mt-2">outils : {p.tools.join(", ")}</div>}
              <div className="mt-4 flex items-center justify-between">
                <span className="font-mono text-white">{p.price_per_run_usd ? `${p.price_per_run_usd} USD / exécution` : "Gratuit"}</span>
                {p.installed ? (p.item_type === "pipeline" ? <button className="btn" onClick={() => run(p.id)}>Lancer</button> : <span className="chip text-neon">Installé</span>)
                  : <button className="btn-ghost" onClick={() => install(p.id)}>Installer</button>}
              </div>
            </div>
          ))}
          {(cat.data?.builtin || []).map((p: any) => (
            <div key={p.key} className="card flex flex-col opacity-90">
              <div className="flex items-center justify-between"><span className="chip text-neon">Intégré · {analysisKind(p.kind)}</span><span className="mono">v{p.version}</span></div>
              <div className="mt-3 font-display text-lg font-semibold text-white">{p.name}</div>
              <p className="mt-1 flex-1 text-sm text-ink-400">{p.description}</p>
              <div className="mono mt-3">{p.platforms.join(", ")}</div>
            </div>
          ))}
        </div>
      )}
      {tab === "publish" && (
        <form onSubmit={publish} className="card grid gap-3 md:grid-cols-2">
          <div><label className="block"><span className="label">Type</span><select className="input" value={form.item_type} onChange={(e) => setForm({ ...form, item_type: e.target.value })}><option value="pipeline">Pipeline</option><option value="agent">Agent</option></select></label></div>
          <div><label className="block"><span className="label">Clé unique</span><input className="input" placeholder="mon-pipeline-amr" value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} /></label></div>
          <div><label className="block"><span className="label">Nom</span><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label></div>
          <div><label className="block"><span className="label">Type d&apos;analyse ou domaine</span><input className="input" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })} /></label></div>
          <div><label className="block"><span className="label">Version</span><input className="input" value={form.version} onChange={(e) => setForm({ ...form, version: e.target.value })} /></label></div>
          <div><label className="block"><span className="label">Prix par exécution (USD)</span><input className="input" type="number" value={form.price_per_run_usd} onChange={(e) => setForm({ ...form, price_per_run_usd: e.target.value })} /></label></div>
          {form.item_type === "pipeline" ? (<>
            <div><label className="block"><span className="label">Code source (HTTPS, dépôt reconnu)</span><input className="input" value={form.source_url} onChange={(e) => setForm({ ...form, source_url: e.target.value })} /></label></div>
            <div><label className="block"><span className="label">Plateformes</span><input className="input" value={form.platforms} onChange={(e) => setForm({ ...form, platforms: e.target.value })} /></label></div>
          </>) : (<>
            <div><label className="block"><span className="label">Outils autorisés</span><input className="input" value={form.tools} onChange={(e) => setForm({ ...form, tools: e.target.value })} /></label></div>
            <div><label className="block"><span className="label">Consignes</span><input className="input" value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} /></label></div>
          </>)}
          <div className="md:col-span-2"><label className="block"><span className="label">Description</span><textarea className="input" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label></div>
          <button className="btn md:col-span-2">Soumettre à validation</button>
        </form>
      )}
      {tab === "mine" && (
        <section className="card">
          <table className="table">
            <thead><tr><th>Publication</th><th>Type</th><th>Statut</th><th>Exécutions</th><th>Revenus éditeur</th></tr></thead>
            <tbody>{(mine.data || []).map((p) => (
              <tr key={p.id}><td className="text-white">{p.name} <span className="mono">v{p.version}</span></td><td>{p.item_type}</td><td><Status value={p.status} /></td>
                <td className="font-mono">{p.runs}</td><td className="font-mono text-white">{p.revenue_usd} USD</td></tr>
            ))}</tbody>
          </table>
          {!mine.data?.length && <Empty>Aucune publication.</Empty>}
        </section>
      )}
    </div>
  );
}
