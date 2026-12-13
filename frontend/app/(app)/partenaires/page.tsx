"use client";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { BrandInfo, BrandMark } from "@/components/Brand";
import { Empty, ErrorBox, Kpi, Notice, PageHeader, Status, Tabs } from "@/components/ui";
import { fmtDate, usd } from "@/lib/labels";

type Tab = "overview" | "clients" | "kits" | "brand";
const TYPES: Record<string, string> = { kit_maker: "Fabricant de kits", distributor: "Distributeur", contributor_network: "Réseau de contributeurs" };
const KIT_TYPES: Record<string, string> = { water_filter: "Filtration d'eau", air_sampler: "Capteur d'air", swab: "Écouvillons", tissue: "Tissus" };
const KIT_STATUS: Record<string, string> = { available: "En stock", sold: "Vendu", used: "Utilisé" };
const SALE: Record<string, string> = { analysis: "Analyse", kit: "Kit activé", subscription: "Abonnement" };
const EMPTY_BRAND = { brand_name: "", brand_tagline: "", primary_color: "#2cf2c0", accent_color: "#8b5cf6", logo_url: "", support_email: "" };

function BrandPreview({ b }: { b: typeof EMPTY_BRAND }) {
  const brand: BrandInfo = { name: b.brand_name || "Votre marque", tagline: b.brand_tagline, primary_color: b.primary_color, accent_color: b.accent_color, logo_url: b.logo_url || null };
  return (
    <div className="rounded-2xl border border-white/[0.08] bg-void-900/70 p-5">
      <div className="label mb-3">Aperçu de l'écran de connexion de vos clients</div>
      <div className="rounded-2xl border p-4" style={{ borderColor: `${b.primary_color}55`, background: `${b.primary_color}12` }}>
        <BrandMark brand={brand} />
        {b.brand_tagline && <p className="mt-2 text-sm text-ink-200">{b.brand_tagline}</p>}
      </div>
      <div className="mt-3 h-9 rounded-xl" style={{ background: `linear-gradient(90deg, ${b.primary_color}, ${b.accent_color})` }} />
    </div>
  );
}

function BrandForm({ value, onChange }: { value: typeof EMPTY_BRAND; onChange: (v: typeof EMPTY_BRAND) => void }) {
  const set = (k: keyof typeof EMPTY_BRAND) => (e: React.ChangeEvent<HTMLInputElement>) => onChange({ ...value, [k]: e.target.value });
  return (
    <div className="space-y-3">
      <div><label className="block"><span className="label">Nom de marque</span><input className="input" required minLength={2} value={value.brand_name} onChange={set("brand_name")} /></label></div>
      <div><label className="block"><span className="label">Signature</span><input className="input" value={value.brand_tagline} onChange={set("brand_tagline")} placeholder="Ex. La biosécurité à portée de main" /></label></div>
      <div className="grid grid-cols-2 gap-3">
        {(["primary_color", "accent_color"] as const).map((k) => (
          <div key={k}><label className="label">{k === "primary_color" ? "Couleur principale" : "Couleur d'accent"}</label>
            <div className="flex gap-2"><input aria-label={k === "primary_color" ? "Couleur principale" : "Couleur d'accent"} type="color" className="h-10 w-12 cursor-pointer rounded-lg border border-white/10 bg-transparent" value={value[k]} onChange={set(k)} />
              <input aria-label={(k === "primary_color" ? "Couleur principale" : "Couleur d'accent") + ", code hexadécimal"} className="input font-mono" value={value[k]} onChange={set(k)} /></div></div>))}
      </div>
      <div><label className="block"><span className="label">Logo (adresse https)</span><input className="input" value={value.logo_url} onChange={set("logo_url")} placeholder="https://…/logo.svg" /></label></div>
      <div><label className="block"><span className="label">E-mail d'assistance</span><input className="input" type="email" value={value.support_email} onChange={set("support_email")} /></label></div>
    </div>
  );
}

function clean(b: typeof EMPTY_BRAND) {
  return { ...b, logo_url: b.logo_url || null, support_email: b.support_email || null };
}

export default function PartnersPage() {
  const [me, setMe] = useState<any>(null);
  const [state, setState] = useState<"loading" | "none" | "ok">("loading");
  const [tab, setTab] = useState<Tab>("overview");
  const [err, setErr] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [apply, setApply] = useState({ ...EMPTY_BRAND, partner_type: "distributor" });
  const [brandForm, setBrandForm] = useState(EMPTY_BRAND);
  const [origin, setOrigin] = useState("");
  const [copied, setCopied] = useState(false);
  const [batch, setBatch] = useState({ kit_type: "water_filter", count: 20 });
  const [sell, setSell] = useState({ n: 5, client: "" });
  const active = me?.status === "active";
  const clients = useApi<any[]>(active ? "/partners/clients" : null);
  const sales = useApi<any[]>(active ? "/partners/sales" : null);
  const kits = useApi<any[]>(active ? "/partners/kits" : null);

  async function load() {
    try {
      const m = await api<any>("/partners/me");
      setMe(m); setState("ok");
      setBrandForm({ brand_name: m.brand.name, brand_tagline: m.brand.tagline || "", primary_color: m.brand.primary_color, accent_color: m.brand.accent_color, logo_url: m.brand.logo_url || "", support_email: m.brand.support_email || "" });
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 404) setState("none"); else setErr(e.message);
    }
  }
  useEffect(() => { setOrigin(window.location.origin); load(); }, []);

  async function submitApply(e: React.FormEvent) {
    e.preventDefault(); setErr(null);
    try { await api("/partners/apply", { method: "POST", json: clean(apply) as any }); await load(); } catch (e: any) { setErr(e.message); }
  }
  async function saveBrand(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setOk(null);
    try { await api("/partners/me/branding", { method: "PATCH", json: clean(brandForm) }); setOk("Marque enregistrée : vos clients la voient dès leur prochaine connexion."); await load(); } catch (e: any) { setErr(e.message); }
  }
  async function makeKits(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setOk(null);
    try { const r = await api<any>("/partners/kits", { method: "POST", json: batch }); setOk(`${r.created} kits créés : ${r.first} → ${r.last}`); kits.reload(); load(); } catch (e: any) { setErr(e.message); }
  }
  async function sellKits(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setOk(null);
    const stock = (kits.data || []).filter((k) => k.status === "available").slice(0, sell.n).map((k) => k.barcode);
    if (!stock.length) { setErr("Plus de kits en stock"); return; }
    try {
      const r = await api<any>("/partners/kits/sell", { method: "POST", json: { barcodes: stock, client_org_id: sell.client ? Number(sell.client) : null } });
      setOk(`${r.sold.length} kits marqués vendus`); kits.reload(); load();
    } catch (e: any) { setErr(e.message); }
  }
  const link = me ? `${origin}/login?ref=${me.referral_code}` : "";
  async function copy() { try { await navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch {} }

  if (state === "loading") return <Empty>Chargement…</Empty>;

  if (state === "none") return (
    <div className="space-y-6">
      <PageHeader kicker="Fabricants de kits, distributeurs, réseaux de contributeurs" title="Devenir partenaire Sentinya"
        subtitle="Proposez Sentinya sous votre marque, suivez vos clients et vos ventes, et touchez une commission sur chaque analyse lancée par les clients que vous apportez." />
      <div className="grid gap-4 md:grid-cols-3">
        {[["Marque blanche", "Votre nom, votre logo et vos couleurs sur l'écran de connexion et dans l'application de vos clients."],
          ["15 % de commission", "Sur chaque analyse lancée par un client apporté, plus 2 USD par kit activé sur le terrain."],
          ["Tableau de bord", "Clients, kits en stock, vendus et utilisés, ventes et commissions, mois par mois."]].map(([t, d]) => (
          <div key={t} className="card"><div className="font-display text-lg text-white">{t}</div><p className="mt-1 text-sm text-ink-400">{d}</p></div>))}
      </div>
      <form onSubmit={submitApply} className="grid gap-6 lg:grid-cols-2">
        <section className="card space-y-3">
          <h2 className="h2">Candidature</h2>
          <div><label className="block"><span className="label">Type de partenaire</span>
            <select className="input" value={apply.partner_type} onChange={(e) => setApply({ ...apply, partner_type: e.target.value })}>
              {Object.entries(TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label></div>
          <BrandForm value={apply} onChange={(v) => setApply({ ...apply, ...v })} />
          <ErrorBox error={err} />
          <button className="btn w-full">Envoyer la candidature</button>
          <p className="text-xs text-ink-400">L'équipe Sentinya valide chaque partenaire avant activation du code de parrainage.</p>
        </section>
        <BrandPreview b={apply} />
      </form>
    </div>
  );

  const k = me.kpis;
  const maxMonth = Math.max(1, ...me.commission_by_month.map((m: any) => m.commission_usd));
  return (
    <div className="space-y-6">
      <PageHeader kicker={`${TYPES[me.partner_type]} · code ${me.referral_code}`} title="Portail partenaires"
        subtitle="Vos clients, vos kits, vos ventes et vos commissions ; votre marque appliquée à l'expérience de vos clients."
        actions={<Tabs value={tab} onChange={setTab} items={[["overview", "Vue d'ensemble"], ["clients", "Clients et ventes"], ["kits", "Kits"], ["brand", "Marque blanche"]]} />} />
      {me.status !== "active" && <Notice tone="amber">Candidature {me.status === "pending_review" ? "en cours d'examen par l'équipe Sentinya" : "refusée"} : le code de parrainage et la gestion des kits s'activent après validation.</Notice>}
      <ErrorBox error={err} />
      {ok && <Notice>{ok}</Notice>}

      {tab === "overview" && (<>
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-5">
          <Kpi label="Clients apportés" value={k.clients} />
          <Kpi label="Analyses (90 j)" value={k.analyses_period} accent="cyan" delay={50} />
          <Kpi label="Commission à verser" value={k.commission_pending_usd} decimals={2} suffix=" $" accent="amber" delay={100} />
          <Kpi label="Commission versée" value={k.commission_paid_usd} decimals={2} suffix=" $" accent="violet" delay={150} />
          <Kpi label="Revenus des contributeurs" value={k.contributors_revenue_usd} decimals={0} suffix=" $" delay={200} hint="données de votre réseau" />
        </div>
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <section className="card">
            <h2 className="h2 mb-4">Commissions par mois</h2>
            {me.commission_by_month.length === 0 ? <Empty>Aucune commission pour l'instant.</Empty> : (
              <div className="flex h-48 items-end gap-3">
                {me.commission_by_month.map((m: any) => (
                  <div key={m.month} className="flex flex-1 flex-col items-center gap-2">
                    <div className="font-mono text-xs text-white">{usd(m.commission_usd)}</div>
                    <div className="w-full rounded-t-lg bg-gradient-to-t from-neon/40 to-neon shadow-glow" style={{ height: `${Math.max(6, (m.commission_usd / maxMonth) * 140)}px` }} />
                    <div className="mono">{m.month}</div>
                  </div>))}
              </div>)}
          </section>
          <section className="card space-y-3">
            <h2 className="h2">Lien de parrainage</h2>
            <p className="text-sm text-ink-400">Toute organisation qui s'inscrit par ce lien devient votre cliente : elle voit votre marque et vous touchez {Math.round(me.commission_rate * 100)} % de ses analyses.</p>
            <div className="break-all rounded-xl border border-white/[0.08] bg-void-900/80 p-3 font-mono text-xs text-white">{link}</div>
            <button className="btn w-full" onClick={copy} disabled={!active}>{copied ? "Lien copié" : "Copier le lien"}</button>
            <div className="grid grid-cols-3 gap-2 text-center text-sm">
              {["available", "sold", "used"].map((s) => <div key={s} className="rounded-xl border border-white/[0.06] p-2"><div className="font-display text-xl text-white">{k.kits[s] || 0}</div><div className="mono">{KIT_STATUS[s]}</div></div>)}
            </div>
          </section>
        </div>
      </>)}

      {tab === "clients" && (
        <div className="grid gap-6">
          <section className="card">
            <h2 className="h2 mb-3">Clients apportés</h2>
            <table className="table"><thead><tr><th>Organisation</th><th>Depuis</th><th>Analyses</th><th>Dernière activité</th><th>Commission</th></tr></thead>
              <tbody>{(clients.data || []).map((c) => (
                <tr key={c.id}><td><div className="text-white">{c.name}</div><div className="mono">{c.country}</div></td><td className="mono whitespace-nowrap">{fmtDate(c.since)}</td>
                  <td className="font-mono">{c.analyses}</td><td className="mono whitespace-nowrap">{c.last_activity_at ? fmtDate(c.last_activity_at) : "—"}</td><td className="font-mono text-neon">{usd(c.commission_usd)}</td></tr>))}</tbody></table>
            {!clients.data?.length && <Empty>Partagez votre lien de parrainage pour apporter vos premiers clients.</Empty>}
          </section>
          <section className="card">
            <h2 className="h2 mb-3">Ventes et commissions</h2>
            <table className="table"><thead><tr><th>Date</th><th>Origine</th><th>Client</th><th>Montant</th><th>Commission</th><th>État</th></tr></thead>
              <tbody>{(sales.data || []).slice(0, 40).map((s) => (
                <tr key={s.id}><td className="mono whitespace-nowrap">{fmtDate(s.created_at)}</td><td>{SALE[s.kind] || s.kind}</td><td>{s.client || "—"}</td>
                  <td className="font-mono">{usd(s.amount_usd)}</td><td className="font-mono text-neon">{s.commission_usd.toFixed(2)} $</td><td><Status value={s.status} /></td></tr>))}</tbody></table>
            {!sales.data?.length && <Empty>Aucune vente.</Empty>}
          </section>
        </div>
      )}

      {tab === "kits" && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
          <div className="space-y-6">
            <form onSubmit={makeKits} className="card space-y-3">
              <h2 className="h2">Créer un lot de kits</h2>
              <p className="text-sm text-ink-400">Chaque kit reçoit un code-barres unique, lisible par l'application terrain.</p>
              <select aria-label="Type de kit" className="input" value={batch.kit_type} onChange={(e) => setBatch({ ...batch, kit_type: e.target.value })}>{Object.entries(KIT_TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
              <input aria-label="Nombre de kits à générer" className="input" type="number" min={1} max={1000} value={batch.count} onChange={(e) => setBatch({ ...batch, count: Number(e.target.value) })} />
              <button className="btn w-full" disabled={!active || me.partner_type === "contributor_network"}>Générer les codes</button>
            </form>
            <form onSubmit={sellKits} className="card space-y-3">
              <h2 className="h2">Enregistrer une vente</h2>
              <select aria-label="Client" className="input" value={sell.client} onChange={(e) => setSell({ ...sell, client: e.target.value })}>
                <option value="">Client hors réseau Sentinya</option>
                {(clients.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
              <input aria-label="Nombre de kits vendus" className="input" type="number" min={1} value={sell.n} onChange={(e) => setSell({ ...sell, n: Number(e.target.value) })} />
              <button className="btn-ghost w-full" disabled={!active}>Marquer {sell.n} kit{sell.n > 1 ? "s" : ""} vendus</button>
            </form>
          </div>
          <section className="card">
            <h2 className="h2 mb-3">Kits</h2>
            <table className="table"><thead><tr><th>Code-barres</th><th>Type</th><th>État</th><th>Client</th><th>Créé le</th></tr></thead>
              <tbody>{(kits.data || []).slice(0, 60).map((x) => (
                <tr key={x.barcode}><td className="font-mono text-white">{x.barcode}</td><td>{KIT_TYPES[x.kit_type] || x.kit_type}</td>
                  <td><span className={`chip ${x.status === "used" ? "text-neon" : x.status === "sold" ? "text-sky-300" : ""}`}>{KIT_STATUS[x.status]}</span></td>
                  <td>{x.client || "—"}</td><td className="mono">{fmtDate(x.created_at)}</td></tr>))}</tbody></table>
            {!kits.data?.length && <Empty>Aucun kit.</Empty>}
          </section>
        </div>
      )}

      {tab === "brand" && (
        <form onSubmit={saveBrand} className="grid gap-6 lg:grid-cols-2">
          <section className="card space-y-3"><h2 className="h2">Marque blanche</h2><BrandForm value={brandForm} onChange={setBrandForm} />
            <button className="btn w-full">Enregistrer</button></section>
          <BrandPreview b={brandForm} />
        </form>
      )}
    </div>
  );
}
