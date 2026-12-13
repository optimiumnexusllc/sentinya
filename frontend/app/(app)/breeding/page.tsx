"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox } from "@/components/ui";
import ResistancePanel from "@/components/ResistancePanel";
import { species } from "@/lib/labels";

export default function BreedingPage() {
  const animals = useApi<any[]>("/breeding/animals");
  const inbreeding = useApi<any>("/breeding/inbreeding");
  const [form, setForm] = useState({ tag: "", species: "goat", sex: "F", sire_id: "", dam_id: "", trait: "", value: "" });
  const [plan, setPlan] = useState<any | null>(null);
  const [trait, setTrait] = useState("");
  const [error, setError] = useState<string | null>(null);

  const list = animals.data || [];
  const traits = Array.from(new Set(list.flatMap((a) => Object.keys(a.traits || {}))));
  const tag = Object.fromEntries(list.map((a) => [a.id, a.tag]));
  const fOf = Object.fromEntries((inbreeding.data?.animals || []).map((a: any) => [a.id, a.inbreeding]));

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api("/breeding/animals", { method: "POST", json: {
        tag: form.tag, species: form.species, sex: form.sex,
        sire_id: form.sire_id ? Number(form.sire_id) : null, dam_id: form.dam_id ? Number(form.dam_id) : null,
        traits: form.trait && form.value ? { [form.trait]: Number(form.value) } : {},
      } });
      setForm({ ...form, tag: "", value: "" });
      animals.reload(); inbreeding.reload();
    } catch (err: any) { setError(err.message); }
  }

  async function propose() {
    setError(null);
    try { setPlan(await api("/breeding/matings", { method: "POST", json: { trait: trait || traits[0], top: 10 } })); }
    catch (err: any) { setError(err.message); }
  }

  return (
    <div className="space-y-6">
      <div><div className="kicker mb-2">Génétique · fonctionnalité 5</div><h1 className="h1">Sélection et résistance aux maladies</h1><p className="mt-1.5 text-sm text-ink-400">Consanguinité, parenté génomique, accouplements, et sélection des reproducteurs dont la descendance résiste aux maladies détectées par la surveillance.</p></div>
      <ErrorBox error={error} />
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="h2">Troupeau</h2>
            <span className="text-sm text-ink-600">Consanguinité moyenne : {((inbreeding.data?.mean_inbreeding || 0) * 100).toFixed(1)} %</span>
          </div>
          <table className="table">
            <thead><tr><th>Animal</th><th>Sexe</th><th>Père</th><th>Mère</th><th>Performances</th><th>Génotypé</th><th>Consanguinité</th></tr></thead>
            <tbody>{list.map((a) => (
              <tr key={a.id}><td className="font-medium">{a.tag}</td><td>{a.sex}</td><td>{tag[a.sire_id] || "—"}</td><td>{tag[a.dam_id] || "—"}</td>
                <td className="text-xs">{Object.entries(a.traits || {}).map(([k, v]) => `${k}: ${v}`).join(", ")}</td>
                <td>{a.genotype ? "Oui" : "Non"}</td>
                <td className={fOf[a.id] > 0.0625 ? "font-medium text-rose-300" : ""}>{((fOf[a.id] || 0) * 100).toFixed(1)} %</td></tr>
            ))}</tbody>
          </table>
          {!list.length && <Empty>Aucun animal enregistré.</Empty>}
        </section>
        <form onSubmit={create} className="card space-y-3">
          <h2 className="h2">Ajouter un animal</h2>
          <input aria-label="Identifiant de l'animal (boucle)" className="input" placeholder="Identifiant (boucle)" required value={form.tag} onChange={(e) => setForm({ ...form, tag: e.target.value })} />
          <div className="grid grid-cols-2 gap-2">
            <select aria-label="Espèce" className="input" value={form.species} onChange={(e) => setForm({ ...form, species: e.target.value })}>
              {["goat", "sheep", "cattle", "poultry", "pig", "fish"].map((s) => <option key={s} value={s}>{species(s)}</option>)}</select>
            <select aria-label="Sexe" className="input" value={form.sex} onChange={(e) => setForm({ ...form, sex: e.target.value })}><option value="F">Femelle</option><option value="M">Mâle</option></select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <select aria-label="Père" className="input" value={form.sire_id} onChange={(e) => setForm({ ...form, sire_id: e.target.value })}>
              <option value="">Père inconnu</option>{list.filter((a) => a.sex === "M").map((a) => <option key={a.id} value={a.id}>{a.tag}</option>)}</select>
            <select aria-label="Mère" className="input" value={form.dam_id} onChange={(e) => setForm({ ...form, dam_id: e.target.value })}>
              <option value="">Mère inconnue</option>{list.filter((a) => a.sex === "F").map((a) => <option key={a.id} value={a.id}>{a.tag}</option>)}</select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input aria-label="Caractère mesuré" className="input" placeholder="Caractère (ex. poids_6m)" value={form.trait} onChange={(e) => setForm({ ...form, trait: e.target.value })} />
            <input aria-label="Valeur" className="input" placeholder="Valeur" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
          </div>
          <button className="btn w-full">Enregistrer</button>
        </form>
      </div>
      <section className="card">
        <div className="mb-3 flex flex-wrap items-end gap-3">
          <div><label className="block"><span className="label">Caractère à améliorer</span>
            <select className="input" value={trait} onChange={(e) => setTrait(e.target.value)}>{traits.map((t) => <option key={t}>{t}</option>)}</select></label></div>
          <button className="btn" onClick={propose} disabled={!traits.length}>Proposer des accouplements</button>
        </div>
        {plan && (
          <>
            <p className="mb-2 text-sm text-ink-600">Méthode : {plan.method === "genomic" ? "génomique (marqueurs SNP)" : "généalogie"} · couples avec une consanguinité attendue supérieure à 6,25 % exclus · recommandations indicatives.</p>
            <table className="table">
              <thead><tr><th>Mâle</th><th>Femelle</th><th>Valeur attendue du produit</th><th>Consanguinité du produit</th></tr></thead>
              <tbody>{plan.matings.map((m: any, i: number) => (
                <tr key={i}><td>{m.sire_tag}</td><td>{m.dam_tag}</td><td>{m.expected_offspring_value > 0 ? "+" : ""}{m.expected_offspring_value.toFixed(2)}</td><td>{(m.expected_inbreeding * 100).toFixed(1)} %</td></tr>
              ))}</tbody>
            </table>
          </>
        )}
      </section>
      <ResistancePanel traits={traits} />
    </div>
  );
}
