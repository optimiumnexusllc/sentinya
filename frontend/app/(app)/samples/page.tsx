"use client";
import { useState } from "react";
import { api, API_URL, getToken } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Status } from "@/components/ui";
import { sampleType } from "@/lib/labels";

const EMPTY = { code: "", sample_type: "water", site_id: "", host_species: "", latitude: "", longitude: "", country: "", platform: "nanopore", consent_data_sharing: false, access_permit_ref: "" };

export default function SamplesPage() {
  const samples = useApi<any[]>("/samples");
  const sites = useApi<any[]>("/surveillance/sites");
  const [form, setForm] = useState<any>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const body: any = { ...form };
    for (const k of ["site_id", "latitude", "longitude"]) body[k] = body[k] === "" ? null : Number(body[k]);
    for (const k of ["host_species", "country", "access_permit_ref"]) if (body[k] === "") body[k] = null;
    try {
      await api("/samples", { method: "POST", json: body });
      setForm(EMPTY);
      samples.reload();
    } catch (err: any) { setError(err.message); }
  }

  async function upload(sampleId: number, file: File) {
    setError(null); setMsg(null);
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API_URL}/api/samples/${sampleId}/reads`, { method: "POST", body: fd, headers: { Authorization: `Bearer ${getToken()}` } });
    const data = await res.json();
    if (!res.ok) return setError(data.detail || "Échec du dépôt");
    setMsg(`Contrôle qualité : ${data.result.passed ? "exploitable" : "à vérifier"} — ${data.result.n_reads} lectures, N50 ${data.result.n50}, Q${data.result.mean_quality}.`);
    samples.reload();
  }

  async function queue(sampleId: number, kind: string) {
    setError(null); setMsg(null);
    try {
      const a = await api<any>("/analyses", { method: "POST", json: { sample_id: sampleId, kind } });
      setMsg(`Analyse #${a.id} (${a.pipeline}) mise en file.`);
    } catch (err: any) { setError(err.message); }
  }

  async function withdraw(id: number) {
    if (!window.confirm("Retirer le consentement ? L'échantillon n'entrera plus dans aucun nouveau jeu de données.")) return;
    try { await api(`/samples/${id}/withdraw-consent`, { method: "POST" }); setMsg("Consentement retiré et inscrit au passeport."); samples.reload(); }
    catch (err: any) { setError(err.message); }
  }

  const set = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  return (
    <div className="space-y-6">
      <div><div className="kicker mb-2">Terrain</div><h1 className="h1">Échantillons</h1><p className="mt-1.5 text-sm text-ink-400">Chaque échantillon reçoit un passeport infalsifiable dès sa collecte.</p></div>
      <form onSubmit={create} className="card grid gap-3 md:grid-cols-4">
        <div><label className="block"><span className="label">Code</span><input className="input" required value={form.code} onChange={set("code")} /></label></div>
        <div><label className="block"><span className="label">Type</span>
          <select className="input" value={form.sample_type} onChange={set("sample_type")}>
            {["water", "air", "soil", "swab", "tissue", "blood", "feather", "leaf", "feces", "surface"].map((t) => <option key={t} value={t}>{sampleType(t)}</option>)}
          </select></label></div>
        <div><label className="block"><span className="label">Site</span>
          <select className="input" value={form.site_id} onChange={set("site_id")}>
            <option value="">—</option>{(sites.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select></label></div>
        <div><label className="block"><span className="label">Plateforme</span>
          <select className="input" value={form.platform} onChange={set("platform")}><option value="nanopore">Nanopore</option><option value="illumina">Illumina</option><option value="sanger">Sanger</option></select></label></div>
        <div><label className="block"><span className="label">Latitude</span><input className="input" value={form.latitude} onChange={set("latitude")} /></label></div>
        <div><label className="block"><span className="label">Longitude</span><input className="input" value={form.longitude} onChange={set("longitude")} /></label></div>
        <div><label className="block"><span className="label">Pays (ISO)</span><input className="input" maxLength={2} value={form.country} onChange={set("country")} /></label></div>
        <div><label className="block"><span className="label">Autorisation d'accès (Nagoya)</span><input className="input" value={form.access_permit_ref} onChange={set("access_permit_ref")} /></label></div>
        <label className="flex items-center gap-2 text-sm md:col-span-3"><input type="checkbox" checked={form.consent_data_sharing} onChange={set("consent_data_sharing")} />
          Le contributeur consent au partage anonymisé de ses données (place de marché, avec partage des revenus)</label>
        <button className="btn">Enregistrer</button>
      </form>
      <ErrorBox error={error || samples.error} />
      {msg && <p className="rounded-lg border border-neon/30 bg-neon/10 p-3 text-sm text-emerald-100">{msg}</p>}
      <section className="card">
        <table className="table">
          <thead><tr><th>Code</th><th>Type</th><th>Pays</th><th>Consentement</th><th>Statut</th><th>Lectures (FASTQ)</th><th>Analyse</th><th></th></tr></thead>
          <tbody>
            {(samples.data || []).map((s) => (
              <tr key={s.id}>
                <td className="font-medium">{s.code}</td><td>{sampleType(s.sample_type)}</td><td>{s.country || "—"}</td>
                <td>{s.consent_data_sharing ? "Oui" : "Non"}</td><td><Status value={s.status} /></td>
                <td><input aria-label={`Déposer un fichier FASTQ pour ${s.code}`} type="file" accept=".fastq,.fq,.gz" className="text-xs text-ink-400 file:mr-2 file:rounded-lg file:border-0 file:bg-white/10 file:px-2 file:py-1 file:text-ink-50" onChange={(e) => e.target.files?.[0] && upload(s.id, e.target.files[0])} /></td>
                <td><select aria-label={`Lancer une analyse pour ${s.code}`} className="input py-1 text-xs" defaultValue="" onChange={(e) => e.target.value && queue(s.id, e.target.value)}>
                  <option value="">Lancer…</option><option value="pathogen_panel">Panel pathogènes</option><option value="metagenomics_16s">Métagénomique 16S</option>
                  <option value="barcoding">Barcoding</option><option value="genotyping">Génotypage</option></select></td>
                <td>{s.consent_data_sharing && <button className="btn-danger text-xs" onClick={() => withdraw(s.id)}>Retirer le consentement</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!samples.data?.length && <Empty>Aucun échantillon pour l'instant.</Empty>}
      </section>
    </div>
  );
}
