"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, Kpi, Status } from "@/components/ui";
import { sampleType } from "@/lib/labels";

const EVENT: Record<string, string> = {
  collected: "Collecte", sequenced: "Séquençage", analyzed: "Analyse", included_in_dataset: "Inclusion dans un jeu de données",
  licensed: "Licence vendue", consent_withdrawn: "Consentement retiré",
};

export default function PassportPanel({ samples }: { samples: any[] }) {
  const payouts = useApi<any>("/datahub/payouts");
  const [pp, setPp] = useState<any>(null);

  async function open(id: number) { setPp(await api(`/datahub/passport/${id}`)); }

  return (
    <>
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Revenus reversés" value={payouts.data?.total_usd} suffix="USD" decimals={2} />
        <Kpi label="En attente de paiement" value={payouts.data?.pending_usd} suffix="USD" decimals={2} accent="amber" delay={60} />
        <Kpi label="Versements" value={payouts.data?.payouts?.length} accent="cyan" delay={120} />
        <Kpi label="Collecteurs payés par mobile money" value={new Set((payouts.data?.payouts || []).filter((p: any) => p.collector).map((p: any) => p.collector)).size} accent="violet" delay={180} />
      </div>
      <div className="grid gap-6 xl:grid-cols-[1fr_1.4fr]">
        <section className="card">
          <h2 className="h2 mb-3">Passeports d&apos;échantillons</h2>
          <div className="max-h-[420px] space-y-1.5 overflow-y-auto pr-1">
            {samples.map((s) => (
              <button key={s.id} onClick={() => open(s.id)} className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left text-sm transition ${pp?.sample.id === s.id ? "border-neon/50 bg-neon/10" : "border-white/[0.05] bg-white/[0.02] hover:border-white/20"}`}>
                <span className="text-white">{s.code}</span><span className="mono">{sampleType(s.sample_type)} · {s.country || "?"}</span>
              </button>
            ))}
          </div>
        </section>
        <section className="card">
          {!pp ? <Empty>Sélectionnez un échantillon pour afficher sa chaîne de traçabilité.</Empty> : (
            <div>
              <div className="mb-4 flex items-center justify-between">
                <h2 className="h2">Passeport · {pp.sample.code}</h2>
                <span className={`chip ${pp.chain_valid ? "text-neon" : "text-rose-300"}`}>{pp.chain_valid ? "✓ Chaîne intègre" : `✗ Chaîne rompue (événement #${pp.broken_at_event})`}</span>
              </div>
              <ol className="relative space-y-4 border-l border-white/10 pl-6">
                {pp.events.map((e: any) => (
                  <li key={e.id} className="relative">
                    <span className="absolute -left-[31px] top-1 h-3 w-3 rounded-full bg-neon shadow-glow" />
                    <div className="flex items-center justify-between"><span className="font-medium text-white">{EVENT[e.event] || e.event}</span><span className="mono">{new Date(e.created_at).toLocaleString("fr-FR")}</span></div>
                    <div className="mt-1 text-xs text-ink-400">{Object.entries(e.detail).map(([k, v]) => `${k} : ${v}`).join(" · ")}</div>
                    <div className="mt-1 font-mono text-[10px] text-ink-600">sha256 {e.hash.slice(0, 32)}… ← {e.prev_hash.slice(0, 12)}…</div>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </section>
      </div>
      <section className="card">
        <h2 className="h2 mb-3">Versements aux contributeurs</h2>
        <table className="table">
          <thead><tr><th>Jeu</th><th>Licence</th><th>Bénéficiaire</th><th>Échantillons</th><th>Montant</th><th>Mode</th><th>Statut</th></tr></thead>
          <tbody>{(payouts.data?.payouts || []).map((p: any) => (
            <tr key={p.id}><td>#{p.dataset_id}</td><td>#{p.license_request_id}</td><td className="text-white">{p.collector || "Organisation"}</td><td className="font-mono">{p.n_samples}</td>
              <td className="font-mono text-neon">{p.amount_usd.toFixed(2)} USD</td><td>{p.method === "mobile_money" ? "Mobile money" : "Virement"}</td><td><Status value={p.status} /></td></tr>
          ))}</tbody>
        </table>
        {!payouts.data?.payouts?.length && <Empty>Aucun versement pour l&apos;instant.</Empty>}
      </section>
    </>
  );
}
