"use client";
/** Rapport d'analyse au format document : identique à l'écran et à l'impression (PDF). */
import { Logo } from "@/components/icons";

const LEVEL: Record<string, { label: string; cls: string }> = {
  ok: { label: "Rien à signaler", cls: "border-emerald-300 bg-emerald-50 text-emerald-900" },
  watch: { label: "À surveiller", cls: "border-amber-300 bg-amber-50 text-amber-900" },
  alert: { label: "Alerte", cls: "border-rose-300 bg-rose-50 text-rose-900" },
  fail: { label: "À refaire", cls: "border-slate-300 bg-slate-100 text-slate-800" },
};

function fmtDate(v?: string | null) {
  if (!v) return "—";
  return new Date(v).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 py-1.5 text-sm">
      <dt className="text-slate-500">{k}</dt>
      <dd className="text-right font-medium text-slate-900">{v ?? "—"}</dd>
    </div>
  );
}

export function ReportView({ report, publicView = false }: { report: any; publicView?: boolean }) {
  const lvl = LEVEL[report.conclusion.level] || LEVEL.watch;
  const rel = report.reliability;
  const s = report.sample;
  const qc = report.qc;
  return (
    <article className="print-area mx-auto max-w-4xl rounded-2xl bg-white p-10 text-slate-800 shadow-[0_30px_80px_-30px_rgba(0,0,0,.8)]">
      <header className="flex items-start justify-between border-b-2 border-slate-900 pb-5">
        <div className="flex items-center gap-3">
          <Logo className="h-11 w-11" />
          <div>
            <div className="font-display text-2xl font-bold text-slate-900">Sentinya</div>
            <div className="text-xs uppercase tracking-[0.2em] text-slate-500">Rapport d'analyse</div>
          </div>
        </div>
        <div className="text-right text-sm">
          <div className="font-semibold text-slate-900">{report.organization}</div>
          <div className="text-slate-500">Échantillon <span className="font-mono">{s.code}</span></div>
          <div className="text-slate-500">Émis le {fmtDate(new Date().toISOString())}</div>
        </div>
      </header>

      <section className={`mt-6 rounded-xl border-2 p-5 ${lvl.cls}`}>
        <div className="text-xs font-bold uppercase tracking-widest">Conclusion · {lvl.label}</div>
        <p className="mt-1 text-lg font-semibold leading-snug">{report.conclusion.text}</p>
      </section>

      <div className="mt-6 grid gap-8 md:grid-cols-2">
        <section>
          <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Échantillon</h3>
          <dl>
            <Row k="Code" v={<span className="font-mono">{s.code}</span>} />
            <Row k="Type" v={s.type_label || s.type} />
            <Row k="Hôte" v={s.host_species} />
            <Row k="Site" v={s.site} />
            <Row k="Prélevé le" v={fmtDate(s.collected_at)} />
            <Row k="Position" v={s.latitude != null ? `${s.latitude}, ${s.longitude}${publicView ? " (arrondie)" : ""}` : "—"} />
            <Row k="Pays" v={s.country} />
          </dl>
        </section>
        <section>
          <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Analyse</h3>
          <dl>
            <Row k="Type" v={report.analysis.kind_label} />
            <Row k="Pipeline validé" v={`${report.analysis.pipeline_name} v${report.analysis.pipeline_version}`} />
            <Row k="Séquençage" v={s.platform} />
            <Row k="Statut" v={report.analysis.status_label || report.analysis.status} />
            <Row k="Terminée le" v={fmtDate(report.analysis.completed_at)} />
            <Row k="Fiabilité" v={`${rel.grade} · ${rel.score}/100`} />
          </dl>
        </section>
      </div>

      {qc && (
        <section className="mt-7">
          <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Qualité des données</h3>
          <div className="grid grid-cols-3 gap-3 md:grid-cols-6">
            {[["Lectures", qc.n_reads?.toLocaleString("fr-FR")], ["N50", qc.n50], ["Phred moyen", qc.mean_quality],
              ["GC", qc.gc_percent != null ? `${qc.gc_percent} %` : "—"], ["Au-dessus du seuil", qc.pct_reads_q_ok != null ? `${qc.pct_reads_q_ok} %` : "—"],
              ["Verdict", qc.passed ? "Conforme" : "Insuffisant"]].map(([k, v]) => (
              <div key={k as string} className="rounded-lg border border-slate-200 p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-slate-500">{k}</div>
                <div className="font-semibold text-slate-900">{v as any}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="mt-7">
        <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Résultats</h3>
        {report.detections.length === 0 ? (
          <p className="text-sm text-slate-600">Aucune détection au-dessus des seuils.</p>
        ) : (
          <table className="w-full text-sm">
            <thead><tr className="border-b-2 border-slate-200 text-left text-xs uppercase tracking-wider text-slate-500">
              <th className="py-2">Cible</th><th>Lectures</th><th>Abondance</th><th>Confiance</th></tr></thead>
            <tbody>
              {report.detections.map((d: any) => (
                <tr key={d.target} className="border-b border-slate-100">
                  <td className="py-2 font-medium text-slate-900">{d.target}
                    {d.notifiable && <span className="ml-2 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-800">RÉGLEMENTÉ</span>}</td>
                  <td className="font-mono">{d.reads}</td>
                  <td>{(d.relative_abundance * 100).toFixed(2)} %</td>
                  <td>{Math.round(d.confidence * 100)} %</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <div className="mt-7 grid gap-8 md:grid-cols-2">
        <section>
          <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Conduite à tenir</h3>
          <ol className="list-decimal space-y-1 pl-5 text-sm">{report.recommendations.map((r: string) => <li key={r}>{r}</li>)}</ol>
        </section>
        <section>
          <h3 className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-500">Fiabilité ({rel.grade})</h3>
          <ul className="space-y-1 text-sm">
            {rel.factors.map((f: any) => (
              <li key={f.name} className="flex justify-between gap-3"><span className="text-slate-600">{f.name}</span>
                <span className="font-mono text-slate-900">{f.points}/{f.max}</span></li>
            ))}
          </ul>
        </section>
      </div>

      <footer className="mt-8 border-t border-slate-200 pt-4 text-[11px] leading-relaxed text-slate-500">
        {report.integrity.input_sha256 && <p>Empreinte SHA-256 du fichier brut : <span className="font-mono">{report.integrity.input_sha256}</span></p>}
        <p className="mt-1">{report.disclaimer}</p>
        {publicView && report.shared && <p className="mt-1">Rapport partagé en lecture seule, valable jusqu'au {fmtDate(report.shared.expires_at)}.</p>}
      </footer>
    </article>
  );
}
