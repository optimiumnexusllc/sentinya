"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Kpi, Notice, PageHeader, Status, Tabs } from "@/components/ui";
import { fmtDateTime, usd } from "@/lib/labels";

type Tab = "providers" | "payments" | "payouts" | "settings";
const METHOD: Record<string, string> = { card: "carte", wallet: "portefeuille", bank: "banque", mobile_money: "mobile money", demo: "démonstration" };

export default function AdminPaymentsPage() {
  const ov = useApi<any>("/admin/payments");
  const [tab, setTab] = useState<Tab>("providers");
  const [err, setErr] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [fx, setFx] = useState("");
  const [packs, setPacks] = useState("");
  const [prov, setProv] = useState<Record<string, string>>({});
  const d = ov.data;

  useEffect(() => {
    if (!d) return;
    setFx(Object.entries(d.settings.fx_rates).map(([k, v]) => `${k}=${v}`).join("\n"));
    setPacks(JSON.stringify(d.settings.credit_packs, null, 2));
  }, [d]);

  const payoutProviders = (d?.providers || []).filter((p: any) => p.enabled && p.payouts);
  const flash = (m: string) => { setOk(m); setErr(null); ov.reload(); };
  async function call(fn: () => Promise<any>, msg: string | ((r: any) => string)) {
    setErr(null); setOk(null);
    try { const r = await fn(); flash(typeof msg === "function" ? msg(r) : msg); } catch (e: any) { setErr(e.message); }
  }
  const toggle = (key: string, enabled: boolean) => {
    const set = new Set<string>(d.settings.disabled_providers);
    enabled ? set.add(key) : set.delete(key);
    call(() => api("/admin/payments/settings", { method: "PUT", json: { disabled_providers: [...set] } }), enabled ? `${key} désactivé` : `${key} activé`);
  };
  function saveSettings() {
    try {
      const rates = Object.fromEntries(fx.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const [k, v] = l.split("="); return [k.trim().toUpperCase(), Number(v)]; }));
      call(() => api("/admin/payments/settings", { method: "PUT", json: { fx_rates: rates, credit_packs: JSON.parse(packs) } }), "Réglages enregistrés");
    } catch { setErr("Offres de crédits : JSON invalide"); }
  }
  function payout(body: any, label: string) {
    if (!window.confirm(`Envoyer réellement ${label} ? Cette opération déplace de l'argent.`)) return;
    call(() => api<any>("/admin/payouts", { method: "POST", json: { ...body, confirm: true } }), (r) => `Versement ${r.reference} : ${r.status}${r.error ? ` (${r.error})` : ""}`);
  }

  const succeeded = (d?.payments || []).filter((p: any) => p.status === "succeeded");
  return (
    <div className="space-y-6">
      <PageHeader kicker="Console · équipe Sentinya" title="Paiements et versements"
        subtitle="Passerelles configurées, routage par pays, encaissements vérifiés et décaissements validés. Les clés restent dans la configuration du serveur, jamais dans la base."
        actions={<Tabs value={tab} onChange={setTab} items={[["providers", "Passerelles"], ["payments", "Encaissements"], ["payouts", "Versements"], ["settings", "Réglages"]]} />} />
      <ErrorBox error={ov.error || err} />
      {ok && <Notice>{ok}</Notice>}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Passerelles actives" value={(d?.providers || []).filter((p: any) => p.enabled).length} />
        <Kpi label="Encaissé" value={Object.values(d?.totals_usd || {}).reduce((a: number, v: any) => a + v, 0)} suffix=" $" accent="cyan" delay={60} />
        <Kpi label="À verser aux contributeurs" value={(d?.payable.contributors || []).reduce((a: number, x: any) => a + x.amount_usd, 0)} decimals={2} suffix=" $" accent="amber" delay={120} />
        <Kpi label="Commissions partenaires dues" value={(d?.payable.partners || []).reduce((a: number, x: any) => a + x.amount_usd, 0)} decimals={2} suffix=" $" accent="violet" delay={180} />
      </div>

      {tab === "providers" && (
        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(d?.providers || []).map((p: any) => (
            <div key={p.key} className={`card space-y-3 ${p.enabled ? "border-neon/25" : ""}`}>
              <div className="flex items-start justify-between gap-2">
                <div><div className="font-display text-lg text-white">{p.label}</div><div className="mono">{p.key} · {Array.isArray(p.currencies) ? p.currencies.join(", ") : p.currencies}</div></div>
                <span className={`chip ${p.enabled ? "text-neon" : p.configured ? "text-amber-200" : "text-ink-400"}`}>{p.enabled ? "Active" : p.configured ? "Désactivée" : "Non configurée"}</span>
              </div>
              <div className="flex flex-wrap gap-1.5">{p.methods.map((m: string) => <span key={m} className="chip">{METHOD[m] || m}</span>)}{p.payouts && <span className="chip text-sky-300">versements</span>}</div>
              <ul className="list-disc space-y-0.5 pl-5 text-xs text-ink-400">{p.notes.map((n: string) => <li key={n}>{n}</li>)}</ul>
              <div className="flex items-center justify-between">
                <span className="mono">{usd(d.totals_usd[p.key] || 0)} encaissés</span>
                {p.configured && <button className={p.enabled ? "btn-ghost px-3 py-1.5 text-xs" : "btn px-3 py-1.5 text-xs"} onClick={() => toggle(p.key, p.enabled)}>{p.enabled ? "Désactiver" : "Activer"}</button>}
              </div>
              {!p.configured && <div className="text-xs text-ink-400">Renseignez ses clés dans le fichier .env du serveur (voir docs/paiements.md).</div>}
            </div>))}
        </section>
      )}

      {tab === "payments" && (
        <section className="card">
          <div className="mb-3 flex items-center justify-between"><h2 className="h2">Derniers encaissements</h2>
            <button className="btn-ghost" onClick={() => call(() => api<any>("/admin/payments/reconcile", { method: "POST" }), (r) => `${r.checked} paiement(s) revérifié(s), ${r.updated} mis à jour`)}>Réconcilier les paiements en attente</button></div>
          <table className="table">
            <thead><tr><th>Date</th><th>Organisation</th><th>Objet</th><th>Moyen</th><th>Montant</th><th>État</th><th></th></tr></thead>
            <tbody>{(d?.payments || []).map((p: any) => (
              <tr key={p.reference}><td className="mono whitespace-nowrap">{fmtDateTime(p.created_at)}</td><td className="text-white">{p.organization}</td>
                <td><div>{p.description}</div><div className="font-mono text-[11px] text-ink-400">{p.reference}</div></td><td>{p.provider || "—"}</td>
                <td className="whitespace-nowrap font-mono">{p.amount_display || usd(p.amount_usd)}</td><td><Status value={p.status} /></td>
                <td className="text-right">{p.provider === "manual" && p.status === "pending" &&
                  <button className="btn px-3 py-1.5 text-xs" onClick={() => { const note = window.prompt("Référence du virement reçu"); if (note) call(() => api(`/admin/payments/${p.reference}/mark-paid`, { method: "POST", json: { note } }), "Virement confirmé"); }}>Confirmer la réception</button>}</td></tr>))}</tbody>
          </table>
          {!d?.payments?.length && <Empty>Aucun encaissement.</Empty>}
          <p className="mt-3 text-xs text-ink-400">{succeeded.length} paiement(s) réglé(s). Les notifications des passerelles arrivent sur /api/payments/webhooks/&lt;passerelle&gt; ; chaque statut est revérifié auprès de la passerelle avant livraison.</p>
        </section>
      )}

      {tab === "payouts" && (
        <div className="space-y-6">
          {!payoutProviders.length && <Notice tone="amber">Aucune passerelle de versement active.</Notice>}
          <div className="grid gap-6 xl:grid-cols-2">
            <section className="card">
              <h2 className="h2 mb-3">Contributeurs de données</h2>
              <table className="table"><thead><tr><th>Bénéficiaire</th><th>Montant</th><th>Passerelle</th><th></th></tr></thead>
                <tbody>{(d?.payable.contributors || []).map((x: any) => (
                  <tr key={x.id}><td><div className="text-white">{x.organization}</div><div className="mono">{x.collector || "compte de l'organisation"}</div></td>
                    <td className="font-mono">{usd(x.amount_usd)}</td>
                    <td><select aria-label={`Passerelle de versement pour ${x.collector || x.organization}`} className="input py-1.5 text-xs" value={prov[`c${x.id}`] || payoutProviders[0]?.key || ""} onChange={(e) => setProv({ ...prov, [`c${x.id}`]: e.target.value })}>
                      {payoutProviders.map((p: any) => <option key={p.key} value={p.key}>{p.key}</option>)}</select></td>
                    <td className="text-right"><button className="btn px-3 py-1.5 text-xs" disabled={!x.beneficiary_ready || !payoutProviders.length}
                      onClick={() => payout({ kind: "contributor", payout_id: x.id, provider: prov[`c${x.id}`] || payoutProviders[0]?.key }, `${usd(x.amount_usd)} à ${x.collector || x.organization}`)}>Verser</button></td></tr>))}</tbody></table>
              {!d?.payable.contributors?.length && <Empty>Rien à verser.</Empty>}
            </section>
            <section className="card">
              <h2 className="h2 mb-3">Commissions des partenaires</h2>
              <table className="table"><thead><tr><th>Partenaire</th><th>Ventes</th><th>Montant</th><th>Compte</th><th></th></tr></thead>
                <tbody>{(d?.payable.partners || []).map((x: any) => (
                  <tr key={x.org_id}><td className="text-white">{x.brand}</td><td className="font-mono">{x.n_sales}</td><td className="font-mono">{usd(x.amount_usd)}</td>
                    <td className="text-xs">{x.account ? `${x.account.provider} · ${x.account.phone || x.account.account_number || x.account.stripe_account}` : <span className="text-amber-200">non renseigné</span>}</td>
                    <td className="text-right"><button className="btn px-3 py-1.5 text-xs" disabled={!x.account}
                      onClick={() => payout({ kind: "partner", partner_org_id: x.org_id, provider: x.account.provider === "manual" ? "manual" : x.account.provider }, `${usd(x.amount_usd)} à ${x.brand}`)}>Verser</button></td></tr>))}</tbody></table>
              {!d?.payable.partners?.length && <Empty>Aucune commission due.</Empty>}
            </section>
          </div>
          <section className="card">
            <h2 className="h2 mb-3">Virements émis</h2>
            <table className="table"><thead><tr><th>Date</th><th>Référence</th><th>Bénéficiaire</th><th>Montant</th><th>Passerelle</th><th>État</th><th></th></tr></thead>
              <tbody>{(d?.transfers || []).map((t: any) => (
                <tr key={t.id}><td className="mono whitespace-nowrap">{fmtDateTime(t.created_at)}</td><td className="font-mono text-xs">{t.reference}</td>
                  <td>{t.beneficiary || t.organization}</td><td className="whitespace-nowrap font-mono">{t.amount_display}</td><td>{t.provider}</td>
                  <td><Status value={t.status} />{t.error && <div className="mt-1 max-w-64 text-xs text-ink-400">{t.error}</div>}</td>
                  <td className="whitespace-nowrap text-right">{t.status === "processing" && <>
                    <button className="btn px-2 py-1 text-xs" onClick={() => call(() => api(`/admin/payouts/${t.id}/confirm`, { method: "POST", json: { succeeded: true } }), "Versement confirmé")}>Reçu</button>{" "}
                    <button className="btn-danger px-2 py-1 text-xs" onClick={() => call(() => api(`/admin/payouts/${t.id}/confirm`, { method: "POST", json: { succeeded: false } }), "Versement marqué en échec")}>Échec</button></>}</td></tr>))}</tbody></table>
            {!d?.transfers?.length && <Empty>Aucun virement.</Empty>}
          </section>
        </div>
      )}

      {tab === "settings" && d && (
        <div className="grid gap-6 xl:grid-cols-3">
          <section className="card space-y-3">
            <h2 className="h2">Taux de change (1 USD =)</h2>
            <p className="text-xs text-ink-400">Les prix sont fixés en dollars puis convertis dans la devise de la passerelle. Mettez ces taux à jour régulièrement.</p>
            <textarea aria-label="Taux de change, un par ligne au format DEVISE=taux" className="input min-h-64 font-mono text-xs" value={fx} onChange={(e) => setFx(e.target.value)} />
          </section>
          <section className="card space-y-3">
            <h2 className="h2">Offres de crédits</h2>
            <textarea aria-label="Offres de crédits au format JSON" className="input min-h-64 font-mono text-xs" value={packs} onChange={(e) => setPacks(e.target.value)} />
            <button className="btn w-full" onClick={saveSettings}>Enregistrer taux et offres</button>
          </section>
          <section className="card space-y-3">
            <h2 className="h2">Routage par pays</h2>
            <p className="text-xs text-ink-400">Ordre des passerelles proposées selon le pays de l'organisation. La première règle qui correspond s'applique ; « * » couvre tous les autres pays.</p>
            <div className="space-y-2">{d.settings.routing.map((r: any, i: number) => (
              <div key={i} className="rounded-xl border border-white/[0.06] p-3 text-xs"><div className="font-mono text-white">{r.countries.join(" ")}</div><div className="mt-1 text-ink-400">{r.providers.join(" → ")}</div></div>))}</div>
            <div className="mono">Plafond par versement : {usd(d.settings.payout_max_usd)} · licence payée avant accès : {d.settings.require_license_payment ? "oui" : "non"}</div>
          </section>
        </div>
      )}
    </div>
  );
}
