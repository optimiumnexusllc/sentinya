"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Status } from "@/components/ui";

export default function AnalysesPage() {
  const analyses = useApi<any[]>("/analyses");
  const [selected, setSelected] = useState<any | null>(null);
  const [detections, setDetections] = useState<any[]>([]);

  async function open(a: any) {
    setSelected(a);
    setDetections(await api<any[]>(`/analyses/${a.id}/detections`));
  }

  return (
    <div className="space-y-6">
      <h1 className="h1">Analyses</h1>
      <ErrorBox error={analyses.error} />
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card">
          <table className="table">
            <thead><tr><th>#</th><th>Type</th><th>Pipeline</th><th>Statut</th><th>Date</th></tr></thead>
            <tbody>
              {(analyses.data || []).map((a) => (
                <tr key={a.id} className="cursor-pointer hover:bg-slate-50" onClick={() => open(a)}>
                  <td>{a.id}</td><td>{a.kind}</td><td className="text-ink-600">{a.pipeline} v{a.pipeline_version}</td>
                  <td><Status value={a.status} /></td><td className="text-ink-600">{new Date(a.created_at).toLocaleDateString("fr-FR")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!analyses.data?.length && <Empty>Aucune analyse.</Empty>}
        </section>
        <section className="card">
          {!selected ? <Empty>Sélectionnez une analyse.</Empty> : (
            <div className="space-y-3 text-sm">
              <h2 className="h2">Analyse #{selected.id} — {selected.kind}</h2>
              {selected.kind === "qc" && selected.result && (
                <dl className="grid grid-cols-2 gap-2">
                  {[["Lectures", selected.result.n_reads], ["Bases", selected.result.total_bases], ["N50", selected.result.n50],
                    ["Longueur moyenne", selected.result.mean_length], ["Qualité moyenne (Phred)", selected.result.mean_quality],
                    ["% lectures au-dessus du seuil", selected.result.pct_reads_q_ok], ["GC %", selected.result.gc_percent]].map(([k, v]) => (
                    <div key={k as string}><dt className="text-xs text-ink-400">{k}</dt><dd className="font-medium">{v as any}</dd></div>
                  ))}
                </dl>
              )}
              {selected.result?.issues?.length > 0 && <p className="rounded bg-amber-50 p-2 text-amber-800">{selected.result.issues.join(" ; ")}</p>}
              {detections.length > 0 && (
                <table className="table">
                  <thead><tr><th>Cible</th><th>Abondance</th><th>Confiance</th></tr></thead>
                  <tbody>{detections.map((d) => (
                    <tr key={d.id}><td>{d.target} {d.notifiable && <span className="ml-1 rounded bg-red-100 px-1 text-xs text-red-800">réglementé</span>}</td>
                      <td>{(d.relative_abundance * 100).toFixed(2)} %</td><td>{Math.round(d.confidence * 100)} %</td></tr>
                  ))}</tbody>
                </table>
              )}
              {selected.status === "queued" && <p className="text-ink-600">En attente d'exécution par un worker de pipelines (Nextflow). Les résultats arrivent via <code>POST /api/analyses/{selected.id}/results</code>.</p>}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
