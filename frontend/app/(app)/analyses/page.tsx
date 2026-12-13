"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Gauge, Notice, PageHeader, Progress, Status } from "@/components/ui";
import { analysisKind } from "@/lib/labels";

export default function AnalysesPage() {
  const analyses = useApi<any[]>("/analyses");
  const benchmarks = useApi<any[]>("/admin/benchmarks");
  const [sel, setSel] = useState<any | null>(null);
  const [detections, setDetections] = useState<any[]>([]);
  const [rel, setRel] = useState<any>(null);
  const [cert, setCert] = useState<any>(null);
  const [verdict, setVerdict] = useState<any>(null);

  async function open(a: any) {
    setSel(a); setCert(null); setVerdict(null);
    setDetections(await api<any[]>(`/analyses/${a.id}/detections`));
    setRel(await api(`/analyses/${a.id}/reliability`));
  }
  async function issue() {
    const c = await api<any>(`/analyses/${sel.id}/certificate`);
    setCert(c);
    setVerdict(await api("/certificates/verify", { method: "POST", json: c }));
  }
  function download() {
    const blob = new Blob([JSON.stringify(cert, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `sentinya-certificat-analyse-${sel.id}.json`;
    a.click();
  }

  const gradeColor: Record<string, string> = { A: "url(#g-neon)", B: "url(#g-neon)", C: "url(#g-amber)", D: "url(#g-violet)" };
  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 2" title="Analyses et fiabilité certifiable"
        subtitle="Chaque résultat reçoit une note de fiabilité expliquée (qualité, performance de référence, force des preuves, pipeline) et un certificat signé, rejouable à l'identique." />
      <ErrorBox error={analyses.error} />
      <div className="grid gap-6 xl:grid-cols-[1fr_1.25fr]">
        <section className="card">
          <table className="table">
            <thead><tr><th>#</th><th>Type</th><th>Pipeline</th><th>Fiabilité</th><th>Statut</th></tr></thead>
            <tbody>
              {(analyses.data || []).map((a) => (
                <tr key={a.id} className={`cursor-pointer ${sel?.id === a.id ? "bg-neon/[0.06]" : ""}`} onClick={() => open(a)}>
                  <td className="mono">{a.id}</td><td className="text-white">{analysisKind(a.kind)}</td><td className="mono">{a.pipeline} v{a.pipeline_version}</td>
                  <td>{a.result?.reliability ? <span className="chip">{a.result.reliability.grade} · {a.result.reliability.score}</span> : <span className="mono">—</span>}</td>
                  <td><Status value={a.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!analyses.data?.length && <Empty>Aucune analyse.</Empty>}
        </section>
        <section className="card">
          {!sel ? <Empty>Sélectionnez une analyse pour voir sa fiabilité et ses résultats.</Empty> : (
            <div className="space-y-5 text-sm">
              <div className="flex items-center justify-between"><h2 className="h2">Analyse #{sel.id} — {analysisKind(sel.kind)}</h2><Status value={sel.status} /></div>
              {rel && (
                <div className="grid gap-5 md:grid-cols-[auto_1fr]">
                  <Gauge value={rel.score} label={rel.grade} sub={`${rel.score} / 100`} color={gradeColor[rel.grade]} />
                  <div className="space-y-3">
                    {rel.factors.map((f: any) => (
                      <div key={f.name}>
                        <div className="mb-1 flex justify-between text-xs"><span className="text-ink-200">{f.name}</span><span className="font-mono text-white">{f.points} / {f.max}</span></div>
                        <Progress value={f.points / f.max} tone={f.points / f.max < 0.5 ? "amber" : "neon"} />
                        <div className="mono mt-0.5">{f.detail}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {rel?.advice?.length > 0 && <Notice tone="amber">{rel.advice.join(" ")}</Notice>}
              {sel.kind === "qc" && sel.result && (
                <dl className="grid grid-cols-3 gap-3">
                  {[["Lectures", sel.result.n_reads], ["N50", sel.result.n50], ["Qualité Phred", sel.result.mean_quality], ["GC %", sel.result.gc_percent],
                    ["Longueur moyenne", sel.result.mean_length], ["Au-dessus du seuil", `${sel.result.pct_reads_q_ok} %`]].map(([k, v]) => (
                    <div key={k as string} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3"><dt className="label">{k}</dt><dd className="font-display text-lg text-white">{v as any}</dd></div>
                  ))}
                </dl>
              )}
              {detections.length > 0 && (
                <table className="table">
                  <thead><tr><th>Cible</th><th>Lectures</th><th>Abondance</th><th>Confiance</th></tr></thead>
                  <tbody>{detections.map((d) => (
                    <tr key={d.id}><td className="text-white">{d.target} {d.notifiable && <span className="ml-1 rounded-full border border-rose-400/40 bg-rose-500/15 px-1.5 text-[10px] text-rose-200">réglementé</span>}</td>
                      <td className="font-mono">{d.reads}</td><td>{(d.relative_abundance * 100).toFixed(2)} %</td><td>{Math.round(d.confidence * 100)} %</td></tr>
                  ))}</tbody>
                </table>
              )}
              <div className="flex flex-wrap gap-2">
                <Link className="btn" href={`/analyses/${sel.id}`}>Rapport complet et partage</Link>
                <button className="btn-ghost" onClick={issue}>Émettre le certificat signé</button>
                {cert && <button className="btn-ghost" onClick={download}>Télécharger (JSON)</button>}
              </div>
              {verdict && <Notice tone={verdict.valid ? "neon" : "amber"}>{verdict.message} · empreinte <code className="font-mono text-xs">{cert.signature.slice(0, 24)}…</code>
                {cert.manifest.input_sha256 && <> · fichier brut SHA-256 <code className="font-mono text-xs">{cert.manifest.input_sha256.slice(0, 16)}…</code></>}</Notice>}
            </div>
          )}
        </section>
      </div>
      <section className="card">
        <h2 className="h2 mb-3">Étalonnage des pipelines (témoins de référence)</h2>
        <table className="table">
          <thead><tr><th>Pipeline</th><th>Version</th><th>Échantillons</th><th>Sensibilité</th><th>Spécificité</th><th>Description</th></tr></thead>
          <tbody>{(benchmarks.data || []).map((b) => (
            <tr key={b.id}><td className="text-white">{b.pipeline_key}</td><td className="mono">{b.pipeline_version}</td><td className="font-mono">{b.n}</td>
              <td className="font-mono text-neon">{b.sensitivity != null ? `${Math.round(b.sensitivity * 100)} %` : "—"}</td>
              <td className="font-mono text-neon">{b.specificity != null ? `${Math.round(b.specificity * 100)} %` : "—"}</td><td className="text-xs">{b.description}</td></tr>
          ))}</tbody>
        </table>
        {!benchmarks.data?.length && <Empty>Aucun étalonnage enregistré.</Empty>}
      </section>
    </div>
  );
}
