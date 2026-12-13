"use client";
/** Choix du moyen de paiement : les options viennent du serveur (pays, devise, passerelles configurées). */
import { useState } from "react";
import { api } from "@/lib/api";

export type PayOption = { provider: string; label: string; methods: string[]; currency: string; amount: number; display: string };

const ICON: Record<string, string> = { card: "Carte", mobile_money: "Mobile money", wallet: "Portefeuille", bank: "Virement" };
const BRAND: Record<string, string> = { wave: "#1dc8ff", cinetpay: "#ff7a00", stripe: "#635bff", paystack: "#0ba4db",
  flutterwave: "#f5a623", manual: "#94a3b8", sandbox: "#2cf2c0" };

/** Lance le paiement puis redirige vers la page de la passerelle (ou la page de retour pour un virement). */
export async function startPayment(path: string, body: Record<string, unknown>) {
  const p = await api<any>(path, { method: "POST", json: body });
  if (p.checkout_url) window.location.href = p.checkout_url;
  return p;
}

export function PayOptions({ options, onPick, busy }: { options: PayOption[]; onPick: (provider: string) => void; busy?: string | null }) {
  if (!options.length) return <div className="text-sm text-amber-200">Aucun moyen de paiement disponible pour votre pays : contactez l'équipe Sentinya.</div>;
  return (
    <div className="grid gap-2">
      {options.map((o) => (
        <button key={o.provider} type="button" aria-busy={busy === o.provider} disabled={!!busy} onClick={() => onPick(o.provider)}
          className="group flex items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3 text-left transition hover:border-neon/40 hover:bg-neon/[0.05] disabled:opacity-50">
          <span className="flex items-center gap-3">
            <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: BRAND[o.provider] || "#fff", boxShadow: `0 0 12px ${BRAND[o.provider] || "#fff"}` }} />
            <span>
              <span className="block text-sm text-white">{o.label}</span>
              <span className="font-mono text-[11px] text-ink-400">{o.methods.map((m) => ICON[m] || m).join(" · ")}</span>
            </span>
          </span>
          <span className="whitespace-nowrap font-display text-white">{busy === o.provider ? "…" : o.display}</span>
        </button>
      ))}
    </div>
  );
}

export function usePay() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function pay(path: string, body: Record<string, unknown>) {
    setBusy(String(body.provider)); setError(null);
    try { await startPayment(path, body); } catch (e: any) { setError(e.message); setBusy(null); }
  }
  return { busy, error, pay };
}
