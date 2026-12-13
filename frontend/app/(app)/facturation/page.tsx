"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { PayOptions, usePay } from "@/components/PayOptions";
import { Empty, ErrorBox, Kpi, Notice, PageHeader, Status } from "@/components/ui";
import { fmtDateTime, usd } from "@/lib/labels";

const PURPOSE: Record<string, string> = { credits: "Crédits d'analyse", license: "Licence de données" };
const EMPTY = { method: "mobile_money", provider: "wave", holder_name: "", phone: "", bank_code: "", account_number: "", stripe_account: "", currency: "XOF" };

export default function BillingPage() {
  const bill = useApi<any>("/billing");
  const acct = useApi<any>("/payout-account");
  const { busy, error, pay } = usePay();
  const [pack, setPack] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [saved, setSaved] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const b = bill.data;
  const sel = b?.packs.find((p: any) => p.id === pack) || b?.packs[1] || b?.packs[0];

  useEffect(() => {
    const a = acct.data?.account;
    if (a) setForm({ ...EMPTY, ...a, account_number: "", phone: a.phone || "", bank_code: a.bank_code || "", stripe_account: a.stripe_account || "" });
  }, [acct.data]);

  async function saveAccount(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setSaved(null);
    const body: any = { ...form };
    for (const k of ["phone", "bank_code", "account_number", "stripe_account"]) if (!body[k]) body[k] = null;
    try { await api("/payout-account", { method: "PUT", json: body }); setSaved("Compte de versement enregistré."); acct.reload(); }
    catch (e: any) { setErr(e.message); }
  }
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });
  const paid = (b?.payments || []).filter((p: any) => p.status === "succeeded");

  return (
    <div className="space-y-6">
      <PageHeader kicker="Compte" title="Facturation et paiements"
        subtitle="Achetez des crédits d'analyse avec le moyen de paiement adapté à votre pays : carte, Wave, mobile money ou virement. Chaque paiement est vérifié auprès de la passerelle avant d'être crédité." />
      <ErrorBox error={bill.error || error} />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Crédits d'analyse" value={b?.credits || 0} />
        <Kpi label="Paiements réglés" value={paid.length} accent="cyan" delay={60} />
        <Kpi label="Total réglé" value={paid.reduce((a: number, p: any) => a + p.amount_usd, 0)} suffix=" $" accent="violet" delay={120} />
        <Kpi label="En attente" value={(b?.payments || []).filter((p: any) => p.status === "pending").length} accent="amber" delay={180} />
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <section className="card space-y-4">
          <h2 className="h2">Acheter des crédits</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {(b?.packs || []).map((p: any) => (
              <button key={p.id} type="button" aria-pressed={sel?.id === p.id} onClick={() => setPack(p.id)}
                className={`rounded-2xl border p-4 text-left transition ${sel?.id === p.id ? "border-neon/50 bg-neon/[0.07] shadow-glow" : "border-white/[0.08] hover:border-white/20"}`}>
                <div className="kicker">{p.name || p.id}</div>
                <div className="mt-1 font-display text-3xl text-white">{p.credits}</div>
                <div className="text-sm text-ink-400">analyses</div>
                <div className="mt-3 font-display text-lg text-neon">{usd(p.price_usd)}</div>
                <div className="mono">{p.unit_price_usd} $ l'analyse</div>
              </button>
            ))}
          </div>
          {sel && (<>
            <div className="label">Moyen de paiement · {sel.credits} crédits</div>
            <PayOptions options={sel.options} busy={busy} onPick={(provider) => pay("/billing/credits", { pack_id: sel.id, provider })} />
            <p className="text-xs text-ink-400">Montants convertis au taux du jour fixé par Sentinya. Vous êtes redirigé vers la page sécurisée de la passerelle ; aucune donnée de carte ne transite par Sentinya.</p>
          </>)}
        </section>

        <form onSubmit={saveAccount} className="card space-y-3">
          <h2 className="h2">Compte de versement</h2>
          <p className="text-sm text-ink-400">Où Sentinya vous verse vos revenus de données et vos commissions de partenaire.</p>
          {acct.data?.account && <Notice>Compte actuel : {acct.data.account.holder_name} · {acct.data.account.provider} · {acct.data.account.phone || acct.data.account.account_number || acct.data.account.stripe_account}</Notice>}
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block"><span className="label">Moyen</span>
              <select className="input" value={form.provider} onChange={(e) => {
                const p = e.target.value; setForm({ ...form, provider: p, method: p === "stripe" ? "stripe" : p === "manual" ? "bank" : form.method, currency: p === "stripe" ? "USD" : form.currency });
              }}>
                <option value="wave">Wave (mobile)</option><option value="flutterwave">Flutterwave (banque ou mobile)</option>
                <option value="stripe">Compte Stripe connecté</option><option value="manual">Virement bancaire</option></select></label></div>
            <div><label className="block"><span className="label">Devise</span><input className="input font-mono" maxLength={3} value={form.currency} onChange={set("currency")} /></label></div>
          </div>
          <div><label className="block"><span className="label">Titulaire</span><input className="input" required minLength={2} value={form.holder_name} onChange={set("holder_name")} /></label></div>
          {form.provider === "wave" && <div><label className="block"><span className="label">Numéro Wave</span><input className="input font-mono" placeholder="+2250700000001" value={form.phone} onChange={set("phone")} /></label></div>}
          {(form.provider === "flutterwave" || form.provider === "manual") && (
            <div className="grid grid-cols-2 gap-3">
              <div><label className="block"><span className="label">Code banque ou opérateur</span><input className="input font-mono" value={form.bank_code} onChange={set("bank_code")} /></label></div>
              <div><label className="block"><span className="label">Numéro de compte</span><input className="input font-mono" placeholder={acct.data?.account?.account_number || ""} value={form.account_number} onChange={set("account_number")} /></label></div>
            </div>)}
          {form.provider === "stripe" && <div><label className="block"><span className="label">Compte Stripe connecté</span><input className="input font-mono" placeholder="acct_…" value={form.stripe_account} onChange={set("stripe_account")} /></label></div>}
          <ErrorBox error={err} />
          {saved && <Notice>{saved}</Notice>}
          <button className="btn w-full">Enregistrer</button>
        </form>
      </div>

      {b?.bank_instructions && (b?.payments || []).some((p: any) => p.provider === "manual" && p.status === "pending") && (
        <Notice tone="amber">Virement en attente : {b.bank_instructions}. Indiquez la référence du paiement dans le libellé.</Notice>)}

      <section className="card">
        <h2 className="h2 mb-3">Historique</h2>
        <table className="table">
          <thead><tr><th>Date</th><th>Objet</th><th>Moyen</th><th>Montant</th><th>Référence</th><th>État</th><th></th></tr></thead>
          <tbody>{(b?.payments || []).map((p: any) => (
            <tr key={p.reference}>
              <td className="mono whitespace-nowrap">{fmtDateTime(p.created_at)}</td>
              <td><div className="text-white">{PURPOSE[p.purpose] || p.purpose}</div><div className="mono">{p.description}</div></td>
              <td>{p.provider_label || "—"}</td>
              <td className="whitespace-nowrap font-mono">{p.amount_display || usd(p.amount_usd)}</td>
              <td className="font-mono text-xs">{p.reference}</td>
              <td><Status value={p.status} />{p.failure_reason && <div className="mt-1 max-w-56 text-xs text-rose-200">{p.failure_reason}</div>}</td>
              <td className="text-right">{p.status === "pending" && p.checkout_url && <a className="btn-ghost px-3 py-1.5 text-xs" href={p.checkout_url}>Reprendre</a>}</td>
            </tr>))}</tbody>
        </table>
        {!b?.payments?.length && <Empty>Aucun paiement.</Empty>}
      </section>
    </div>
  );
}
