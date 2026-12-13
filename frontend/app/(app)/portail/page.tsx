"use client";
import { useEffect, useMemo, useState } from "react";
import { api, API_URL, getToken } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { PayOptions, usePay } from "@/components/PayOptions";
import { Empty, ErrorBox, Kpi, Notice, PageHeader, Progress, Status, Tabs } from "@/components/ui";
import { fmtDate, sampleType, usd } from "@/lib/labels";

type Tab = "catalog" | "contracts" | "api";
const LICENSE: Record<string, string> = { non_exclusive: "Non exclusive", exclusive: "Exclusive", research: "Recherche", subscription: "Abonnement" };

export default function DataPortalPage() {
  const [tab, setTab] = useState<Tab>("catalog");
  const catalog = useApi<any[]>("/datahub/catalog");
  const contracts = useApi<any[]>("/datahub/contracts");
  const keys = useApi<any[]>("/keys");
  const [q, setQ] = useState("");
  const [detail, setDetail] = useState<any>(null);
  const [use, setUse] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [keyName, setKeyName] = useState("");
  const [newKey, setNewKey] = useState<string | null>(null);
  const [origin, setOrigin] = useState("https://app.sentinya.com");
  const [paying, setPaying] = useState<any>(null);
  const payer = usePay();
  async function openPay(ref: string) { setPaying(await api(`/payments/${ref}`)); }
  useEffect(() => setOrigin(window.location.origin), []);

  const list = useMemo(() => (catalog.data || []).filter((d) => `${d.name} ${d.niche} ${d.description}`.toLowerCase().includes(q.toLowerCase())), [catalog.data, q]);
  const c = contracts.data || [];
  const active = c.filter((x) => x.active);

  async function open(id: number) { setErr(null); setMsg(null); setUse(""); setDetail(await api(`/datahub/catalog/${id}`)); }
  async function request() {
    try {
      await api(`/datahub/catalog/${detail.id}/license`, { method: "POST", json: { intended_use: use } });
      setMsg("Demande envoyée : l'équipe Sentinya vérifie l'usage prévu avant d'accorder la licence.");
      setDetail(await api(`/datahub/catalog/${detail.id}`)); contracts.reload();
    } catch (e: any) { setErr(e.message); }
  }
  async function download(id: number, format: "csv" | "json") {
    setErr(null);
    const res = await fetch(`${API_URL}/api/datahub/licenses/${id}/download?format=${format}`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!res.ok) { setErr((await res.json().catch(() => ({}))).detail || "Téléchargement refusé"); return; }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = (res.headers.get("content-disposition") || "").match(/filename="(.+)"/)?.[1] || `licence-${id}.${format}`;
    a.click();
    contracts.reload();
  }
  async function createKey(e: React.FormEvent) {
    e.preventDefault();
    try { const k = await api<any>("/keys", { method: "POST", json: { name: keyName, scopes: ["data:read"] } }); setNewKey(k.key); setKeyName(""); keys.reload(); }
    catch (e: any) { setErr(e.message); }
  }
  async function revokeKey(id: number) { await api(`/keys/${id}`, { method: "DELETE" }); keys.reload(); }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Entreprises d'IA, agrochimie, biotech, recherche" title="Portail de données"
        subtitle="Des jeux de données biologiques conformes (consentement, Nagoya, biosécurité), pseudonymisés et traçables. Les contributeurs sont rémunérés à chaque licence."
        actions={<Tabs value={tab} onChange={setTab} items={[["catalog", "Catalogue"], ["contracts", "Mes contrats"], ["api", "Accès API"]]} />} />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Jeux publiés" value={catalog.data?.length || 0} />
        <Kpi label="Contrats actifs" value={active.length} accent="cyan" delay={60} />
        <Kpi label="Téléchargements" value={c.reduce((a, x) => a + (x.downloads || 0), 0)} accent="violet" delay={120} />
        <Kpi label="Clés d'accès actives" value={(keys.data || []).filter((k) => !k.revoked).length} accent="amber" delay={180} />
      </div>
      <ErrorBox error={err || catalog.error} />

      {tab === "catalog" && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          <section className="space-y-3">
            <input aria-label="Rechercher un jeu de données" className="input" placeholder="Rechercher : sol, crevette, volaille, Afrique de l'Ouest…" value={q} onChange={(e) => setQ(e.target.value)} />
            {list.length === 0 && <Empty>Aucun jeu de données publié pour cette recherche.</Empty>}
            {list.map((d) => (
              <button key={d.id} onClick={() => open(d.id)} className={`card w-full text-left transition hover:border-neon/30 ${detail?.id === d.id ? "border-neon/40 shadow-glow" : ""}`}>
                <div className="flex items-start justify-between gap-3">
                  <div><div className="kicker">{d.niche}</div><div className="mt-1 font-display text-lg text-white">{d.name}</div></div>
                  <div className="text-right"><div className="font-display text-xl text-neon">{usd(d.price_usd)}</div><div className="mono">{LICENSE[d.license_type] || d.license_type}</div></div>
                </div>
                <p className="mt-2 line-clamp-2 text-sm text-ink-400">{d.description || "—"}</p>
                <div className="mt-3 flex flex-wrap gap-2 text-xs">
                  <span className="chip">{d.stats?.n_samples ?? 0} échantillons</span>
                  {Object.keys(d.stats?.countries || {}).map((k) => <span key={k} className="chip">{k}</span>)}
                  {Object.keys(d.stats?.sample_types || {}).map((k) => <span key={k} className="chip">{sampleType(k)}</span>)}
                </div>
              </button>
            ))}
          </section>
          <section className="card h-fit space-y-5">
            {!detail ? <Empty>Choisissez un jeu de données pour voir ses statistiques, son schéma et un aperçu.</Empty> : (<>
              <div><div className="kicker">{detail.niche}</div><h2 className="mt-1 font-display text-2xl text-white">{detail.name}</h2>
                <p className="mt-1 text-sm text-ink-400">{detail.description}</p></div>
              <div className="grid grid-cols-2 gap-3">
                {[["Enregistrements", detail.stats.n_records], ["Période", detail.stats.period ? `${detail.stats.period.from} → ${detail.stats.period.to}` : "—"],
                  ["Avec position", detail.stats.with_gps], ["Lectures (médiane)", detail.stats.median_reads?.toLocaleString("fr-FR") ?? "—"]].map(([k, v]) => (
                  <div key={k as string} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3"><div className="label">{k}</div><div className="font-display text-lg text-white">{v as any}</div></div>))}
              </div>
              {detail.stats.top_taxa.length > 0 && (
                <div><div className="label mb-2">Taxons les plus fréquents</div>
                  <div className="space-y-1.5">{detail.stats.top_taxa.slice(0, 6).map((t: any) => (
                    <div key={t.taxon} className="grid grid-cols-[1fr_120px_40px] items-center gap-3 text-sm"><span className="truncate italic text-ink-200">{t.taxon}</span>
                      <Progress value={t.n_records / Math.max(1, detail.stats.n_records)} /><span className="text-right font-mono text-ink-400">{t.n_records}</span></div>))}</div></div>)}
              <div><div className="label mb-2">Schéma</div>
                <table className="table"><tbody>{detail.schema.map(([f, d]: string[]) => <tr key={f}><td className="font-mono text-neon">{f}</td><td className="text-ink-200">{d}</td></tr>)}</tbody></table></div>
              <div><div className="label mb-2">Aperçu (5 enregistrements)</div>
                <div className="overflow-x-auto"><table className="table text-xs">
                  <thead><tr><th>Identifiant</th><th>Type</th><th>Pays</th><th>Mois</th><th>Position</th><th>Taxon principal</th></tr></thead>
                  <tbody>{detail.preview.map((r: any) => (
                    <tr key={r.record_id}><td className="font-mono">{r.record_id.slice(0, 12)}…</td><td>{sampleType(r.sample_type)}</td><td>{r.country}</td><td className="whitespace-nowrap font-mono">{r.collected_month}</td>
                      <td className="whitespace-nowrap font-mono">{r.latitude != null ? `${r.latitude}, ${r.longitude}` : "—"}</td>
                      <td className="italic">{r.taxa[0] ? `${r.taxa[0].taxon} (${(r.taxa[0].relative_abundance * 100).toFixed(1)} %)` : "—"}</td></tr>))}</tbody>
                </table></div></div>
              <Notice>Contrat type : {detail.terms.months} mois, {detail.terms.max_downloads} téléchargements. Exclus : {detail.terms.excluded}.</Notice>
              {detail.my_license ? (
                <div className="flex items-center justify-between rounded-xl border border-white/[0.06] p-3 text-sm"><span>Votre demande de licence</span><Status value={detail.my_license.status} /></div>
              ) : (
                <div className="space-y-2">
                  <label className="block"><span className="label">Usage prévu (vérifié avant accord)</span>
                  <textarea className="input min-h-20" value={use} onChange={(e) => setUse(e.target.value)} placeholder="Ex. entraînement d'un modèle de prédiction de la fertilité des sols" /></label>
                  <button className="btn w-full" disabled={use.trim().length < 10} onClick={request}>Demander une licence · {usd(detail.price_usd)}</button>
                </div>)}
              {msg && <Notice>{msg}</Notice>}
            </>)}
          </section>
        </div>
      )}

      {tab === "contracts" && (
        <section className="card">
          <table className="table">
            <thead><tr><th>Jeu de données</th><th>Licence</th><th>Statut</th><th>Validité</th><th>Téléchargements</th><th>Dernier accès</th><th></th></tr></thead>
            <tbody>{c.map((x) => (
              <tr key={x.id}>
                <td><div className="text-white">{x.dataset}</div><div className="mono">{usd(x.price_usd)} · demandé le {fmtDate(x.requested_at)}</div></td>
                <td>{LICENSE[x.license_type] || x.license_type}</td>
                <td><Status value={x.status === "approved" ? (x.awaiting_payment ? "pending" : x.active ? "active" : "expired") : x.status} />{x.awaiting_payment && <div className="mt-1 text-xs text-amber-200">à payer</div>}</td>
                <td className="mono">{x.ends_at ? `jusqu'au ${fmtDate(x.ends_at)}` : "—"}</td>
                <td className="w-40">{x.max_downloads ? <><Progress value={x.downloads / x.max_downloads} tone={x.downloads / x.max_downloads > 0.8 ? "amber" : "neon"} /><div className="mono mt-1">{x.downloads} / {x.max_downloads}</div></> : "—"}</td>
                <td className="mono">{x.last_access_at ? fmtDate(x.last_access_at) : "jamais"}</td>
                <td className="whitespace-nowrap text-right">{x.awaiting_payment && x.payment && <button className="btn px-3 py-1.5 text-xs" onClick={() => openPay(x.payment.reference)}>Payer {usd(x.payment.amount_usd)}</button>}{x.active && <><button className="btn px-3 py-1.5 text-xs" onClick={() => download(x.id, "csv")}>CSV</button> <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => download(x.id, "json")}>JSON</button></>}</td>
              </tr>))}</tbody>
          </table>
          {c.length === 0 && <Empty>Aucun contrat. Demandez une licence depuis le catalogue.</Empty>}
          {paying && (
            <div className="mt-5 rounded-2xl border border-neon/30 bg-neon/[0.04] p-5">
              <div className="mb-3 flex items-center justify-between"><div><div className="kicker">Régler la licence</div><div className="mt-1 text-white">{paying.description}</div></div>
                <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => setPaying(null)}>Fermer</button></div>
              <PayOptions options={paying.options || []} busy={payer.busy} onPick={(provider) => payer.pay(`/payments/${paying.reference}/checkout`, { provider })} />
              {payer.error && <div className="mt-2 text-sm text-rose-200">{payer.error}</div>}
              <p className="mt-3 text-xs text-ink-400">L'accès aux données et la rémunération des contributeurs s'ouvrent dès la confirmation du paiement par la passerelle.</p>
            </div>)}
        </section>
      )}

      {tab === "api" && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
          <section className="card space-y-4">
            <h2 className="h2">Clés d'accès</h2>
            <form onSubmit={createKey} className="flex gap-2"><input aria-label="Nom de la clé" className="input" placeholder="Nom de la clé (ex. pipeline d'entraînement)" required minLength={2} value={keyName} onChange={(e) => setKeyName(e.target.value)} /><button className="btn shrink-0">Créer</button></form>
            {newKey && <Notice>Clé affichée une seule fois :<br /><code className="break-all font-mono text-xs text-white">{newKey}</code></Notice>}
            <table className="table"><thead><tr><th>Nom</th><th>Préfixe</th><th>Dernière utilisation</th><th></th></tr></thead>
              <tbody>{(keys.data || []).map((k) => (
                <tr key={k.id}><td className="text-white">{k.name}</td><td className="font-mono">{k.prefix}…</td><td className="mono">{k.last_used_at ? fmtDate(k.last_used_at) : "jamais"}</td>
                  <td className="text-right">{k.revoked ? <Status value="revoked" /> : <button className="btn-danger px-2 py-1 text-xs" onClick={() => revokeKey(k.id)}>Révoquer</button>}</td></tr>))}</tbody></table>
            {!keys.data?.length && <Empty>Aucune clé.</Empty>}
          </section>
          <section className="card space-y-3">
            <h2 className="h2">Intégrer les données à vos pipelines</h2>
            <p className="text-sm text-ink-400">La lecture complète d'un jeu (première page) compte pour un téléchargement ; les pages suivantes sont libres.</p>
            <pre className="overflow-x-auto rounded-xl border border-white/[0.06] bg-void-900/80 p-4 font-mono text-xs leading-relaxed text-ink-200">{`# Vos licences actives
curl -H "X-API-Key: $SENTINYA_KEY" ${origin}/api/v1/data/licenses

# Enregistrements, par pages de 1 000
curl -H "X-API-Key: $SENTINYA_KEY" \\
  "${origin}/api/v1/data/licenses/<id>/records?offset=0&limit=1000"

# Python
import requests
url = "${origin}/api/v1/data/licenses/<id>/records"
offset = 0
while offset is not None:
    page = requests.get(url, params={"offset": offset, "limit": 1000},
                        headers={"X-API-Key": KEY}).json()
    traiter(page["records"])
    offset = page["next_offset"]`}</pre>
          </section>
        </div>
      )}
    </div>
  );
}
