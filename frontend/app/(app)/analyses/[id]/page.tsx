"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { ReportView } from "@/components/ReportView";
import { Empty, ErrorBox, Notice } from "@/components/ui";

const STATE: Record<string, string> = { active: "Actif", expired: "Expiré", revoked: "Révoqué" };

export default function AnalysisReportPage() {
  const { id } = useParams<{ id: string }>();
  const report = useApi<any>(`/analyses/${id}/report`);
  const shares = useApi<any[]>(`/analyses/${id}/shares`);
  const [label, setLabel] = useState("");
  const [days, setDays] = useState(14);
  const [link, setLink] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function share() {
    try {
      const s = await api<any>(`/analyses/${id}/shares`, { method: "POST", json: { label, expires_days: days } });
      setLink(`${window.location.origin}${s.path}`);
      setCopied(false);
      setLabel("");
      shares.reload();
    } catch (e: any) { setErr(e.message); }
  }
  async function revoke(sid: number) {
    await api(`/shares/${sid}`, { method: "DELETE" });
    shares.reload();
  }
  async function copy() {
    if (!link) return;
    try { await navigator.clipboard.writeText(link); setCopied(true); } catch { setCopied(false); }
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/analyses" className="text-sm text-ink-400 hover:text-neon">← Analyses</Link>
          <h1 className="h1 mt-1">Rapport de l'analyse #{id}</h1>
        </div>
        <div className="flex gap-2">
          <button className="btn" onClick={() => window.print()}>Imprimer ou enregistrer en PDF</button>
        </div>
      </div>
      <ErrorBox error={report.error || err} />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div>{report.data ? <ReportView report={report.data} /> : !report.error && <Empty>Chargement du rapport…</Empty>}</div>
        <aside className="no-print card h-fit space-y-4">
          <div>
            <h2 className="h2">Partager en lecture seule</h2>
            <p className="mt-1 text-sm text-ink-400">Le destinataire voit le rapport sans compte. La position est arrondie à environ 10 km ; le lien expire et peut être révoqué.</p>
          </div>
          <input aria-label="Destinataire du lien de partage" className="input" placeholder="Destinataire (ex. vétérinaire, client)" value={label} onChange={(e) => setLabel(e.target.value)} />
          <label className="block"><span className="label">Durée de validité</span>
          <select className="input" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[1, 7, 14, 30, 90].map((d) => <option key={d} value={d}>{d} jour{d > 1 ? "s" : ""}</option>)}
          </select></label>
          <button className="btn w-full" onClick={share}>Créer un lien de partage</button>
          {link && (
            <Notice>
              <div className="break-all font-mono text-xs">{link}</div>
              <button className="btn-ghost mt-2 w-full" onClick={copy}>{copied ? "Copié" : "Copier le lien"}</button>
              <div className="mt-1 text-xs text-ink-400">Ce lien ne sera plus affiché : copiez-le maintenant.</div>
            </Notice>
          )}
          <div>
            <div className="label mb-2">Liens existants</div>
            {(shares.data || []).length === 0 && <div className="text-sm text-ink-400">Aucun lien.</div>}
            <ul className="space-y-2">
              {(shares.data || []).map((s) => (
                <li key={s.id} className="flex items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-sm">
                  <div>
                    <div className="text-white">{s.label || "Sans nom"}</div>
                    <div className="mono">{STATE[s.state]} · {s.views} vue{s.views > 1 ? "s" : ""} · jusqu'au {new Date(s.expires_at).toLocaleDateString("fr-FR")}</div>
                  </div>
                  {s.state === "active" && <button className="btn-danger px-2 py-1 text-xs" onClick={() => revoke(s.id)}>Révoquer</button>}
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>
    </div>
  );
}
