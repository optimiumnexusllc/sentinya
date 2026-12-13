"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorBox, Progress } from "@/components/ui";

export default function ResistancePanel({ traits }: { traits: string[] }) {
  const [disease, setDisease] = useState("Peste des petits ruminants");
  const [res, setRes] = useState<any>(null);
  const [wRes, setWRes] = useState(2);
  const [wTrait, setWTrait] = useState(1);
  const [trait, setTrait] = useState("");
  const [plan, setPlan] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (!trait && traits.length) setTrait(traits[0]); }, [traits, trait]);

  async function load() {
    try { setRes(await api(`/breeding/resistance?disease=${encodeURIComponent(disease)}`)); setError(null); }
    catch (e: any) { setError(e.message); }
  }
  async function index() {
    const weights: Record<string, number> = { [`resistance:${disease}`]: wRes };
    if (trait && wTrait > 0) weights[trait] = wTrait;
    try { setPlan(await api("/breeding/index-matings", { method: "POST", json: { weights, top: 8 } })); setError(null); }
    catch (e: any) { setError(e.message); }
  }
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const max = Math.max(0.0001, ...(res?.ranking || []).map((r: any) => Math.abs(r.ebv)));
  return (
    <section className="card space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="h2">Résistance aux maladies</h2><p className="text-xs text-ink-400">Les événements sanitaires et la surveillance alimentent la sélection. Les mâles avec descendance sont évalués par test sur descendance.</p></div>
        <div className="flex gap-2"><input aria-label="Maladie à classer" className="input w-72" value={disease} onChange={(e) => setDisease(e.target.value)} /><button className="btn-ghost" onClick={load}>Classer</button></div>
      </div>
      <ErrorBox error={error} />
      {res && (
        <div className="grid gap-6 xl:grid-cols-2">
          <div>
            <div className="mono mb-2">{res.n_animals_with_records} animaux avec données · {res.surveillance_detections} détection(s) de la maladie sur vos sites</div>
            <div className="space-y-2.5">
              {res.ranking.map((r: any) => (
                <div key={r.animal_id}>
                  <div className="mb-1 flex justify-between text-xs"><span className="text-white">{r.tag} <span className="mono">{r.method === "progeny_test" ? `test sur ${r.n_progeny} descendants` : "individuel"} · précision {Math.round(r.accuracy * 100)} %</span></span>
                    <span className={`font-mono ${r.ebv >= 0 ? "text-neon" : "text-rose-300"}`}>{r.ebv >= 0 ? "+" : ""}{r.ebv.toFixed(3)}</span></div>
                  <Progress value={(r.ebv + max) / (2 * max)} tone={r.ebv >= 0 ? "neon" : "rose"} />
                </div>
              ))}
            </div>
          </div>
          <div className="space-y-3">
            <div className="label">Index de sélection</div>
            <div className="grid grid-cols-2 gap-3">
              <div><label className="block"><span className="label">Poids résistance : {wRes}</span><input type="range" min={0} max={5} step={0.5} value={wRes} onChange={(e) => setWRes(Number(e.target.value))} className="w-full accent-[#2cf2c0]" /></label></div>
              <div><label className="block"><span className="label">Poids « {trait} » : {wTrait}</span><input type="range" min={0} max={5} step={0.5} value={wTrait} onChange={(e) => setWTrait(Number(e.target.value))} className="w-full accent-[#2cf2c0]" /></label></div>
            </div>
            <button className="btn w-full" onClick={index}>Accouplements selon l&apos;index</button>
            {plan && (
              <table className="table">
                <thead><tr><th>Mâle</th><th>Femelle</th><th>Index attendu</th><th>Consanguinité</th></tr></thead>
                <tbody>{plan.matings.map((m: any, i: number) => (
                  <tr key={i}><td className="text-white">{m.sire_tag}</td><td>{m.dam_tag}</td><td className="font-mono text-neon">{m.expected_offspring_value.toFixed(2)}</td><td className="font-mono">{(m.expected_inbreeding * 100).toFixed(1)} %</td></tr>
                ))}</tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
