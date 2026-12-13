"use client";
/** Retour de la passerelle : le statut affiché vient toujours du serveur, qui le revérifie auprès de la passerelle. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, getToken } from "@/lib/api";
import { Logo } from "@/components/icons";

const STATE: Record<string, [string, string, string]> = {
  succeeded: ["Paiement confirmé", "Merci : votre paiement est vérifié et vos droits sont activés.", "text-neon"],
  pending: ["Paiement en cours de confirmation", "La passerelle n'a pas encore confirmé le paiement. Cette page se met à jour toute seule.", "text-amber-300"],
  failed: ["Paiement non abouti", "Aucun montant n'a été validé. Vous pouvez réessayer avec un autre moyen.", "text-rose-300"],
  expired: ["Session expirée", "Le délai de paiement est dépassé. Relancez le paiement.", "text-rose-300"],
  cancelled: ["Paiement annulé", "Ce paiement a été remplacé ou abandonné.", "text-ink-400"],
  open: ["Paiement à régler", "Choisissez un moyen de paiement pour régler cette facture.", "text-amber-300"],
};

export default function PaymentReturnPage() {
  const [p, setP] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [params, setParams] = useState<{ ref: string; bank: boolean; cancel: boolean }>({ ref: "", bank: false, cancel: false });
  const [instructions, setInstructions] = useState<string | null>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const ref = q.get("ref") || "";
    setParams({ ref, bank: q.get("virement") === "1", cancel: q.get("annule") === "1" });
    if (!getToken()) { window.location.href = `/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`; return; }
    if (q.get("virement") === "1") api<any>("/billing").then((b) => setInstructions(b.bank_instructions)).catch(() => {});
    let n = 0;
    const load = async () => {
      try {
        const r = await api<any>(`/payments/${encodeURIComponent(ref)}?refresh=true`);
        setP(r);
        if (r.status === "pending" && q.get("virement") !== "1" && ++n < 20) setTimeout(load, 3000);
      } catch (e: any) { setErr(e.message); }
    };
    load();
  }, []);

  const s = p ? STATE[params.bank && p.status === "pending" ? "open" : p.status] || STATE.pending : null;
  const back = p?.purpose === "license" ? "/portail" : "/facturation";
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div role="status" aria-live="polite" className="card-glow w-full max-w-lg space-y-5 !p-8 text-center">
        <Logo className="mx-auto h-12 w-12" />
        {err && <p className="text-rose-200">{err}</p>}
        {!p && !err && <p className="text-ink-400">Vérification du paiement…</p>}
        {p && s && (<>
          <div>
            <div className={`font-display text-2xl font-semibold ${s[2]}`}>{params.bank && p.status === "pending" ? "Virement attendu" : s[0]}</div>
            <p className="mt-2 text-sm text-ink-200">{params.bank && p.status === "pending" ? "Effectuez le virement ci-dessous ; l'équipe Sentinya confirme le paiement à réception des fonds." : s[1]}</p>
          </div>
          <dl className="space-y-1.5 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4 text-left text-sm">
            <div className="flex justify-between"><dt className="text-ink-400">Objet</dt><dd className="text-white">{p.description}</dd></div>
            <div className="flex justify-between"><dt className="text-ink-400">Montant</dt><dd className="font-mono text-white">{p.amount_display}</dd></div>
            <div className="flex justify-between"><dt className="text-ink-400">Moyen</dt><dd className="text-white">{p.provider_label}</dd></div>
            <div className="flex justify-between"><dt className="text-ink-400">Référence</dt><dd className="font-mono text-white">{p.reference}</dd></div>
          </dl>
          {params.bank && instructions && <p className="rounded-xl border border-amber-400/30 bg-amber-400/10 p-3 text-left text-sm text-amber-100">{instructions}<br />Libellé : <b className="font-mono">{p.reference}</b></p>}
          {params.cancel && p.status !== "succeeded" && <p className="text-sm text-ink-400">Vous avez quitté la page de paiement.</p>}
          <Link className="btn w-full" href={back}>{p.status === "succeeded" ? "Continuer" : "Retour"}</Link>
        </>)}
      </div>
    </main>
  );
}
