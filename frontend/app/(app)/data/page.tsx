"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Status } from "@/components/ui";
import PassportPanel from "@/components/PassportPanel";
import { sampleType } from "@/lib/labels";

const NICHES = [
  ["soil_microbiome_eu", "Microbiomes de sols européens"],
  ["marine_species", "Espèces marines"],
  ["medicinal_plants", "Plantes médicinales"],
  ["livestock_pathogens", "Pathogènes d'élevage"],
  ["aquaculture", "Aquaculture"],
];

export default function DataPage() {
  const samples = useApi<any[]>("/samples");
  const datasets = useApi<any[]>("/datahub/datasets");
  const catalog = useApi<any[]>("/datahub/catalog");
  const [form, setForm] = useState({ name: "", niche: NICHES[0][0], description: "", license_type: "non_exclusive" });
  const [picked, setPicked] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const ds = await api<any>("/datahub/datasets", { method: "POST", json: { ...form, sample_ids: picked } });
      setInfo(`Brouillon créé : ${ds.sample_ids.length} échantillon(s) retenu(s), ${ds.excluded.length} écarté(s). Prix indicatif ${ds.price_usd} USD.`);
      setPicked([]);
      datasets.reload();
    } catch (err: any) { setError(err.message); }
  }

  async function submit(id: number) {
    try { await api(`/datahub/datasets/${id}/submit`, { method: "POST" }); datasets.reload(); }
    catch (err: any) { setError(err.message); }
  }

  async function license(id: number) {
    const use = window.prompt("Usage prévu des données (ex. entraînement d'un modèle) :");
    if (!use) return;
    try { await api(`/datahub/catalog/${id}/license`, { method: "POST", json: { intended_use: use } }); setInfo("Demande de licence envoyée pour validation."); }
    catch (err: any) { setError(err.message); }
  }

  return (
    <div className="space-y-6">
      <div><div className="kicker mb-2">Fonctionnalité 6</div><h1 className="h1">Données, passeports et revenus</h1></div>
      <p className="text-sm text-ink-600">Seuls les échantillons avec consentement, géolocalisation et autorisation d'accès (Nagoya) entrent dans un jeu de données. Chaque publication est validée par l'équipe Sentinya (conformité et biosécurité). Une part des revenus revient aux contributeurs.</p>
      <ErrorBox error={error} />
      {info && <p className="rounded-lg border border-neon/30 bg-neon/10 p-3 text-sm text-emerald-100">{info}</p>}
      <form onSubmit={create} className="card space-y-3">
        <h2 className="h2">Constituer un jeu de données</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <input aria-label="Nom du jeu de données" className="input" placeholder="Nom" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <select aria-label="Niche" className="input" value={form.niche} onChange={(e) => setForm({ ...form, niche: e.target.value })}>{NICHES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <select aria-label="Type de licence" className="input" value={form.license_type} onChange={(e) => setForm({ ...form, license_type: e.target.value })}>
            <option value="non_exclusive">Licence non exclusive</option><option value="subscription">Abonnement avec mises à jour</option>
            <option value="exclusive_niche">Exclusivité sur la niche</option><option value="secure_enclave">Environnement sécurisé (sans copie)</option></select>
        </div>
        <textarea aria-label="Description" className="input" placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <div className="max-h-48 overflow-y-auto rounded-lg border border-white/10 bg-void-900/60 p-2 text-sm">
          {(samples.data || []).map((s) => (
            <label key={s.id} className="flex items-center gap-2 py-0.5">
              <input type="checkbox" checked={picked.includes(s.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, s.id] : picked.filter((i) => i !== s.id))} />
              {s.code} · {sampleType(s.sample_type)} · {s.country || "?"} {s.consent_data_sharing ? "" : <span className="text-xs text-rose-300">(sans consentement)</span>}
            </label>
          ))}
        </div>
        <button className="btn" disabled={!picked.length}>Créer le brouillon</button>
      </form>
      <section className="card">
        <h2 className="h2 mb-3">Mes jeux de données</h2>
        <table className="table">
          <thead><tr><th>Nom</th><th>Niche</th><th>Échantillons</th><th>Écartés</th><th>Prix</th><th>Statut</th><th></th></tr></thead>
          <tbody>{(datasets.data || []).map((d) => (
            <tr key={d.id}><td className="font-medium">{d.name}</td><td>{d.niche}</td><td>{d.sample_ids.length}</td>
              <td className="text-xs">{d.excluded.map((x: any) => `#${x.sample_id} : ${x.reason}`).join(" ; ") || "—"}</td>
              <td>{d.price_usd} USD</td><td><Status value={d.status} /></td>
              <td>{d.status === "draft" && <button className="btn-ghost text-xs" onClick={() => submit(d.id)}>Soumettre</button>}</td></tr>
          ))}</tbody>
        </table>
        {!datasets.data?.length && <Empty>Aucun jeu de données.</Empty>}
      </section>
      <section className="card">
        <h2 className="h2 mb-3">Catalogue publié</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {(catalog.data || []).map((d) => (
            <div key={d.id} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 text-sm">
              <div className="font-medium">{d.name}</div>
              <div className="text-ink-600">{d.niche} · {d.stats.n_samples} échantillons · pays : {Object.keys(d.stats.countries || {}).join(", ")}</div>
              <div className="mt-2 flex items-center justify-between"><span>{d.price_usd} USD · {d.license_type}</span>
                <button className="btn-ghost text-xs" onClick={() => license(d.id)}>Demander une licence</button></div>
            </div>
          ))}
        </div>
        {!catalog.data?.length && <Empty>Le catalogue est vide pour l'instant.</Empty>}
      </section>
      <PassportPanel samples={samples.data || []} />
    </div>
  );
}
