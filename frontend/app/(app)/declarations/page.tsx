"use client";
import { useState } from "react";
import { api, API_URL, getToken } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Notice, PageHeader, Status } from "@/components/ui";
import { species } from "@/lib/labels";

const FIELDS: [string, string, string][] = [["susceptible", "Effectif sensible", "number"], ["cases", "Cas", "number"], ["deaths", "Morts", "number"],
  ["confirmatory_lab", "Laboratoire agréé de confirmation", "text"], ["lab_reference", "Référence du laboratoire", "text"], ["remarks", "Remarques", "text"]];

export default function DeclarationsPage() {
  const decls = useApi<any[]>("/declarations");
  const [sel, setSel] = useState<any>(null);
  const [form, setForm] = useState<any>({});
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);

  function open(d: any) {
    setSel(d);
    setForm(Object.fromEntries(FIELDS.map(([k]) => [k, d.data[k] ?? ""])));
    setText("");
    setError(null);
  }

  async function save() {
    const body: any = {};
    for (const [k, , t] of FIELDS) if (form[k] !== "" && form[k] != null) body[k] = t === "number" ? Number(form[k]) : form[k];
    try { const d = await api<any>(`/declarations/${sel.id}`, { method: "PATCH", json: body }); setSel(d); decls.reload(); setError(null); }
    catch (e: any) { setError(e.message); }
  }

  async function sign() {
    try { const d = await api<any>(`/declarations/${sel.id}/sign`, { method: "POST" }); setSel(d); decls.reload(); setError(null); }
    catch (e: any) { setError(e.message); }
  }

  async function exportText() {
    const r = await fetch(`${API_URL}/api/declarations/${sel.id}/export`, { headers: { Authorization: `Bearer ${getToken()}` } });
    setText(await r.text());
  }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 7" title="Déclarations officielles pré-remplies"
        subtitle="Quand une alerte sur une maladie réglementée est confirmée, Sentinya prépare la déclaration. Le vétérinaire complète les effectifs et la confirmation du laboratoire agréé, puis signe. La transmission se fait par les canaux officiels du pays." />
      <ErrorBox error={error} />
      <div className="grid gap-6 xl:grid-cols-[1fr_1.4fr]">
        <section className="card">
          <h2 className="h2 mb-3">Déclarations</h2>
          <div className="space-y-2">
            {(decls.data || []).map((d) => (
              <button key={d.id} onClick={() => open(d)} className={`w-full rounded-xl border p-3 text-left text-sm transition ${sel?.id === d.id ? "border-neon/50 bg-neon/10" : "border-white/[0.06] bg-white/[0.02] hover:border-white/20"}`}>
                <div className="flex items-center justify-between"><span className="text-white">#{d.id} · {d.data.disease_suspected.join(", ")}</span><Status value={d.status} /></div>
                <div className="mono mt-1">{d.data.epidemiological_unit.name} · {d.data.reporting_country} · {d.missing_fields.length} champ(s) à compléter</div>
              </button>
            ))}
            {!decls.data?.length && <Empty>Aucune déclaration : elles apparaissent quand une alerte réglementée est confirmée.</Empty>}
          </div>
        </section>
        <section className="card">
          {!sel ? <Empty>Sélectionnez une déclaration.</Empty> : (
            <div className="space-y-4">
              <div className="flex items-center justify-between"><h2 className="h2">Déclaration #{sel.id}</h2><Status value={sel.status} /></div>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="label">Maladie suspectée</dt><dd className="text-white">{sel.data.disease_suspected.join(", ")}</dd></div>
                <div><dt className="label">Espèce</dt><dd className="text-white">{species(sel.data.species)}</dd></div>
                <div><dt className="label">Unité épidémiologique</dt><dd className="text-white">{sel.data.epidemiological_unit.name}</dd></div>
                <div><dt className="label">Première détection</dt><dd className="text-white">{sel.data.first_detection_date}</dd></div>
                <div className="col-span-2"><dt className="label">Diagnostic</dt><dd className="text-ink-200">{sel.data.diagnostic.method} — {sel.data.diagnostic.screening_result}</dd></div>
              </dl>
              <div className="grid grid-cols-2 gap-3">
                {FIELDS.map(([k, l, t]) => (
                  <div key={k} className={k === "remarks" || k === "confirmatory_lab" ? "col-span-2" : ""}>
                    <label className="block"><span className="label">{l}{sel.missing_fields.includes(k) && <span className="ml-1 text-amber-300">• requis</span>}</span>
                    <input className="input" type={t} disabled={sel.status !== "draft"} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                {sel.status === "draft" && <><button className="btn-ghost" onClick={save}>Enregistrer</button><button className="btn" onClick={sign} disabled={sel.missing_fields.length > 0}>Signer (vétérinaire)</button></>}
                <button className="btn-ghost" onClick={exportText}>Exporter le texte</button>
              </div>
              {sel.signature && <Notice>Signée le {new Date(sel.signed_at).toLocaleString("fr-FR")} · empreinte <code className="font-mono text-xs">{sel.signature}</code></Notice>}
              {text && <pre className="whitespace-pre-wrap rounded-xl border border-white/[0.06] bg-void-900/80 p-4 font-mono text-xs text-ink-200">{text}</pre>}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
