"use client";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { ReportView } from "@/components/ReportView";

/** Page publique d'un rapport partagé : aucune session, aucun jeton de compte envoyé. */
export default function SharedReportPage() {
  const { token } = useParams<{ token: string }>();
  const [report, setReport] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_URL}/api/public/reports/${encodeURIComponent(token)}`)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Lien invalide");
        return r.json();
      })
      .then(setReport)
      .catch((e) => setError(e.message));
  }, [token]);

  return (
    <div className="min-h-screen px-4 py-10">
      <div className="no-print mx-auto mb-6 flex max-w-4xl items-center justify-between">
        <span className="kicker">Rapport partagé · lecture seule</span>
        {report && <button className="btn" onClick={() => window.print()}>Imprimer ou PDF</button>}
      </div>
      {error && (
        <div className="mx-auto max-w-lg card text-center">
          <h1 className="h2">Ce lien n'est plus valable</h1>
          <p className="mt-2 text-sm text-ink-400">{error}. Demandez un nouveau lien à l'organisation qui vous l'a envoyé.</p>
        </div>
      )}
      {!report && !error && <div className="text-center text-ink-400">Chargement…</div>}
      {report && <ReportView report={report} publicView />}
    </div>
  );
}
