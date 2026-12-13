"use client";
/** Page de paiement de démonstration : imite une passerelle, sans aucun débit réel. */
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken } from "@/lib/api";

export default function SandboxCheckout() {
  const { ref } = useParams<{ ref: string }>();
  const [p, setP] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) { window.location.href = `/login?next=/paiement/bac-a-sable/${ref}`; return; }
    api(`/payments/${ref}`).then(setP).catch((e) => setErr(e.message));
  }, [ref]);

  async function finish(succeed: boolean) {
    setBusy(true);
    try {
      await api(`/payments/sandbox/${ref}/complete`, { method: "POST", json: { succeed } });
      window.location.href = `/paiement/retour?ref=${ref}${succeed ? "" : "&annule=1"}`;
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f6f7fb] p-6 text-slate-800">
      <div className="w-full max-w-md overflow-hidden rounded-3xl bg-white shadow-[0_30px_80px_-30px_rgba(15,23,42,.35)]">
        <div className="bg-gradient-to-r from-emerald-400 to-sky-400 px-6 py-3 text-center text-xs font-bold uppercase tracking-[0.2em] text-slate-900">
          Bac à sable · aucun argent réel
        </div>
        <div className="space-y-5 p-7">
          {err && <p className="text-rose-600">{err}</p>}
          {p && (<>
            <div>
              <div className="text-sm text-slate-500">Paiement à Sentinya (OPTIMIUM NEXUS LLC)</div>
              <div className="mt-1 text-3xl font-bold text-slate-900">{p.amount_display}</div>
              <div className="text-sm text-slate-500">{p.description}</div>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4 text-sm">
              <div className="flex justify-between"><span className="text-slate-500">Référence</span><span className="font-mono">{p.reference}</span></div>
              <div className="mt-1 flex justify-between"><span className="text-slate-500">État</span><span>{p.status}</span></div>
            </div>
            <button disabled={busy || p.status === "succeeded"} onClick={() => finish(true)} className="w-full rounded-xl bg-slate-900 py-3.5 font-semibold text-white disabled:opacity-50">Simuler un paiement réussi</button>
            <button disabled={busy || p.status === "succeeded"} onClick={() => finish(false)} className="w-full rounded-xl border border-slate-300 py-3 font-medium text-slate-700 disabled:opacity-50">Simuler un refus</button>
            <p className="text-center text-xs text-slate-400">Cette page n'existe que si SENTINYA_PAYMENTS_SANDBOX est activé. Désactivez-le en production.</p>
          </>)}
        </div>
      </div>
    </main>
  );
}
