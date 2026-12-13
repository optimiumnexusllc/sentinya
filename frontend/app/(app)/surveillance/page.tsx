"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { SiteMap } from "@/components/SiteMap";
import { Badge, Empty, ErrorBox, Kpi, Live, Notice, PageHeader, Sparkline, Status, Tabs } from "@/components/ui";
import { fmtDateTime, species, SPECIES } from "@/lib/labels";

type Filter = "todo" | "open" | "done" | "all";
const FILTERS: Record<Filter, (a: any) => boolean> = {
  todo: (a) => a.status === "pending_review",
  open: (a) => ["pending_review", "acknowledged", "confirmed"].includes(a.status),
  done: (a) => ["dismissed", "closed"].includes(a.status),
  all: () => true,
};
const ACTIONS: Record<string, [string, string, string][]> = {
  pending_review: [["acknowledge", "Prendre en charge", "btn-ghost"], ["confirm", "Confirmer", "btn"], ["dismiss", "Écarter", "btn-danger"]],
  acknowledged: [["confirm", "Confirmer", "btn"], ["dismiss", "Écarter", "btn-danger"]],
  confirmed: [["close", "Clôturer", "btn-ghost"]],
  dismissed: [["reopen", "Rouvrir", "btn-ghost"], ["close", "Clôturer", "btn-ghost"]],
  closed: [["reopen", "Rouvrir", "btn-ghost"]],
};

export default function SurveillancePage() {
  const ov = useApi<any>("/surveillance/overview?days=60");
  const me = useApi<any>("/auth/me");
  const [siteId, setSiteId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>("open");
  const [alertId, setAlertId] = useState<number | null>(null);
  const [timeline, setTimeline] = useState<any[]>([]);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", species: "poultry", latitude: "", longitude: "", country: "CI" });
  const [plan, setPlan] = useState<any>(null);

  useEffect(() => { const t = setInterval(() => ov.reload(), 30000); return () => clearInterval(t); }, [ov.reload]);
  const sites: any[] = ov.data?.sites || [];
  const alerts: any[] = ov.data?.alerts || [];
  const site = sites.find((s) => s.id === siteId) || sites[0];
  const shown = useMemo(() => alerts.filter(FILTERS[filter]).filter((a) => !siteId || a.site_id === siteId), [alerts, filter, siteId]);
  const alert = alerts.find((a) => a.id === alertId);
  const k = ov.data?.kpis || {};

  async function openAlert(id: number) {
    setAlertId(id); setNote(""); setErr(null);
    setTimeline(await api(`/surveillance/alerts/${id}/timeline`));
  }
  async function act(action: string) {
    setErr(null);
    try {
      const r = await api<any>(`/surveillance/alerts/${alertId}/actions`, { method: "POST", json: { action, note } });
      setTimeline(r.timeline); setNote(""); ov.reload();
    } catch (e: any) { setErr(e.message); }
  }
  async function toggle(key: string, value: boolean) {
    await api(`/surveillance/sites/${site.id}/context`, { method: "PATCH", json: { [key]: value } });
    ov.reload();
  }
  async function createSite(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/surveillance/sites", { method: "POST", json: { ...form, latitude: form.latitude ? Number(form.latitude) : null, longitude: form.longitude ? Number(form.longitude) : null } });
      setForm({ ...form, name: "", latitude: "", longitude: "" }); ov.reload();
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Santé animale" title="Tableau de surveillance"
        subtitle="Carte des risques, tendances par site, détections et gestion des alertes. Une maladie réglementée n'est confirmée que par un vétérinaire."
        actions={<div className="flex items-center gap-3"><Live label="Actualisé toutes les 30 s" /><Link href="/mur" className="btn-ghost">Mode écran mural</Link></div>} />
      <ErrorBox error={ov.error} />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-5">
        <Kpi label="Sites suivis" value={k.sites || 0} />
        <Kpi label="Risque élevé" value={k.sites_red || 0} accent="violet" delay={50} hint={`${k.sites_orange || 0} en risque modéré`} />
        <Kpi label="Alertes ouvertes" value={k.alerts_open || 0} accent="amber" delay={100} />
        <Kpi label="À valider" value={k.alerts_to_review || 0} accent="amber" delay={150} />
        <Kpi label="Maladies réglementées" value={k.notifiable_open || 0} accent="violet" delay={200} hint="suspectées, non clôturées" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <section className="card space-y-3">
          <div className="flex items-center justify-between"><h2 className="h2">Carte des sites</h2>
            <div className="flex gap-3 text-xs text-ink-400">{[["#34d399", "Faible"], ["#fbbf24", "Modéré"], ["#fb7185", "Élevé"]].map(([c, l]) => <span key={l} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{l}</span>)}</div>
          </div>
          <SiteMap sites={sites} selected={site?.id} height={400} onSelect={(id) => setSiteId(id === siteId ? null : id)} />
          <div className="mono">Cliquez un site pour filtrer · le chiffre au centre = alertes ouvertes</div>
        </section>
        <section className="card space-y-4">
          {!site ? <Empty>Aucun site.</Empty> : (<>
            <div className="flex items-start justify-between gap-3">
              <div><div className="kicker">{species(site.species)}</div><h2 className="h2 mt-1">{site.name}</h2></div>
              <div className="text-right"><Badge level={site.risk_level} /><div className="mt-1 font-display text-2xl text-white">{Math.round(site.risk_score)}<span className="text-sm text-ink-400">/100</span></div></div>
            </div>
            <div><div className="label mb-1">Tendance du risque (60 jours)</div><Sparkline points={site.history.map((h: any) => h.score)} width={420} height={70} fluid /></div>
            <div>
              <div className="label mb-2">Détections récentes</div>
              {site.detections.length === 0 ? <div className="text-sm text-ink-400">Aucune détection.</div> : (
                <ul className="space-y-1.5 text-sm">{site.detections.map((d: any) => (
                  <li key={d.target} className="flex items-center justify-between gap-2"><span className="text-white">{d.target}{d.notifiable && <span className="ml-2 chip text-rose-200">réglementé</span>}</span>
                    <span className="whitespace-nowrap font-mono text-ink-200">{(d.relative_abundance * 100).toFixed(2)} % · {Math.round(d.confidence * 100)} %</span></li>))}</ul>)}
            </div>
            <div className="flex flex-wrap gap-2">
              <button className={site.mortality_reported ? "btn-danger" : "btn-ghost"} onClick={() => toggle("mortality_reported", !site.mortality_reported)}>{site.mortality_reported ? "Mortalité signalée" : "Signaler une mortalité"}</button>
              <Link className="btn-ghost" href="/samples">Nouveau prélèvement</Link>
            </div>
          </>)}
        </section>
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <section className="card">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="h2">Alertes {siteId && <span className="text-sm text-ink-400">· {site?.name} <button className="underline" onClick={() => setSiteId(null)}>tout voir</button></span>}</h2>
            <Tabs value={filter} onChange={setFilter} items={[["todo", "À valider"], ["open", "Ouvertes"], ["done", "Traitées"], ["all", "Toutes"]]} />
          </div>
          <table className="table">
            <thead><tr><th>Niveau</th><th>Alerte</th><th>Site</th><th>Émise</th><th>État</th></tr></thead>
            <tbody>{shown.map((a) => (
              <tr key={a.id} onClick={() => openAlert(a.id)} className={`cursor-pointer ${alertId === a.id ? "bg-neon/[0.06]" : ""}`}>
                <td><Badge level={a.level} /></td>
                <td className="text-white">{a.title}{a.notifiable && <div className="text-xs text-rose-300">Maladie réglementée suspectée</div>}</td>
                <td>{a.site}</td><td className="mono whitespace-nowrap">{fmtDateTime(a.created_at)}</td><td><Status value={a.status} /></td></tr>))}</tbody>
          </table>
          {shown.length === 0 && <Empty>Aucune alerte dans cette vue.</Empty>}
        </section>
        <section className="card space-y-4">
          {!alert ? <Empty>Sélectionnez une alerte pour la traiter.</Empty> : (<>
            <div className="flex items-start justify-between gap-3"><h2 className="h2">{alert.title}</h2><Status value={alert.status} /></div>
            {alert.notifiable && <Notice tone="amber">Maladie réglementée : seul un vétérinaire peut confirmer. La confirmation prépare la déclaration officielle.</Notice>}
            {alert.recommendations.length > 0 && <ul className="list-disc space-y-1 pl-5 text-sm text-ink-200">{alert.recommendations.map((r: string) => <li key={r}>{r}</li>)}</ul>}
            <textarea aria-label="Note sur l'alerte" className="input min-h-20" placeholder="Note (obligatoire pour écarter une alerte)" value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="flex flex-wrap gap-2">
              {(ACTIONS[alert.status] || []).map(([a, l, cls]) => (
                <button key={a} className={cls} disabled={a === "confirm" && alert.notifiable && me.data?.role !== "veterinarian"}
                  title={a === "confirm" && alert.notifiable && me.data?.role !== "veterinarian" ? "Réservé au vétérinaire" : ""} onClick={() => act(a)}>{l}</button>))}
              <button className="btn-ghost" disabled={!note.trim()} onClick={() => act("comment")}>Commenter</button>
              {alert.status === "confirmed" && alert.notifiable && <Link className="btn-ghost" href="/declarations">Déclaration</Link>}
            </div>
            <ErrorBox error={err} />
            <div>
              <div className="label mb-2">Chronologie</div>
              <ol className="relative space-y-3 border-l border-white/10 pl-5">
                {timeline.map((e) => (
                  <li key={`${e.id}-${e.action}`} className="relative">
                    <span className={`absolute -left-[26px] top-1 h-2.5 w-2.5 rounded-full ${e.action === "confirm" ? "bg-rose-400" : e.action === "close" ? "bg-ink-400" : "bg-neon"}`} />
                    <div className="text-sm text-white">{e.label} <span className="text-ink-400">· {e.user}</span></div>
                    <div className="mono">{fmtDateTime(e.created_at)}</div>
                    {e.note && e.action !== "created" && <div className="mt-0.5 text-sm text-ink-200">{e.note}</div>}
                  </li>))}
              </ol>
            </div>
          </>)}
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={createSite} className="card space-y-3">
          <h2 className="h2">Ajouter un site</h2>
          <input aria-label="Nom du site" className="input" placeholder="Nom du site" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <select aria-label="Espèce" className="input" value={form.species} onChange={(e) => setForm({ ...form, species: e.target.value })}>
            {Object.entries(SPECIES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          <div className="grid grid-cols-3 gap-2">
            <input aria-label="Latitude" className="input" placeholder="Latitude" inputMode="decimal" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} />
            <input aria-label="Longitude" className="input" placeholder="Longitude" inputMode="decimal" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} />
            <input aria-label="Pays, code à deux lettres" className="input" placeholder="Pays" maxLength={2} value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value.toUpperCase() })} />
          </div>
          <div className="flex gap-2"><button className="btn flex-1">Ajouter</button>
            <button type="button" className="btn-ghost flex-1" onClick={async () => setPlan(await api("/surveillance/sampling-plan", { method: "POST", json: { species: form.species } }))}>Plan de prélèvement</button></div>
        </form>
        <section className="card text-sm">
          <h2 className="h2 mb-2">Plan de prélèvement conseillé</h2>
          {!plan ? <div className="text-ink-400">Choisissez une espèce puis « Plan de prélèvement ».</div> : (<>
            <p className="text-ink-200">{species(plan.species)} : {plan.matrices.join(", ")} · {plan.sampling_points} points · {plan.samples_per_week} série(s) par semaine</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-ink-200">{plan.notes.map((n: string) => <li key={n}>{n}</li>)}</ul>
          </>)}
        </section>
      </div>
    </div>
  );
}
