"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, getToken } from "@/lib/api";
import { cachedBoot, newClientId, queue, QueueItem, shrinkPhoto, storeBoot, syncQueue } from "@/lib/fieldQueue";
import { Icon, Logo } from "@/components/icons";
import { Scanner } from "@/components/terrain/Scanner";
import { BrandInfo, BrandMark } from "@/components/Brand";

type Tab = "home" | "sample" | "animals" | "observe" | "queue";
const TYPE_LABEL: Record<string, string> = {
  water: "Eau", air: "Air", surface: "Surface", feces: "Fèces", feather: "Plumes", swab: "Écouvillon",
  tissue: "Tissu", blood: "Sang", soil: "Sol", leaf: "Feuille",
};
const SPECIES: Record<string, string> = { poultry: "Volaille", shrimp: "Crevettes", goat: "Caprins", sheep: "Ovins",
  cattle: "Bovins", pig: "Porcins", fish: "Poissons", tilapia: "Tilapia" };
const sp = (v?: string) => (v ? SPECIES[v] || v : "");
const RISK: Record<string, string> = { green: "bg-emerald-400", orange: "bg-amber-400", red: "bg-rose-500" };
const RISK_LABEL: Record<string, string> = { green: "Faible", orange: "Modéré", red: "Élevé" };
const SYMPTOMS = ["Toux", "Diarrhée", "Baisse de ponte", "Abattement", "Mortalité brutale", "Respiration difficile", "Boiterie", "Fièvre"];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block space-y-1.5"><span className="label">{label}</span>{children}</label>;
}

export default function TerrainApp() {
  const [boot, setBoot] = useState<any>(null);
  const [online, setOnline] = useState(true);
  const [tab, setTab] = useState<Tab>("home");
  const [items, setItems] = useState<QueueItem[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [brand, setBrand] = useState<BrandInfo | null>(null);
  useEffect(() => { window.scrollTo({ top: 0 }); }, [tab]);

  const refreshQueue = useCallback(async () => setItems(await queue.all()), []);
  const flash = (m: string) => { setToast(m); setTimeout(() => setToast(null), 3200); };

  const sync = useCallback(async () => {
    if (syncing) return;
    setSyncing(true);
    const r = await syncQueue(refreshQueue);
    setSyncing(false);
    await refreshQueue();
    if (r.sent) flash(`${r.sent} envoi${r.sent > 1 ? "s" : ""} synchronisé${r.sent > 1 ? "s" : ""}`);
    else if (r.failed) flash("Certains envois ont été refusés : voir l'onglet Envois");
    if (!r.offline) {
      try { const b = await api("/field/bootstrap"); setBoot(b); storeBoot(b); } catch {}
    }
  }, [syncing, refreshQueue]);

  useEffect(() => {
    if (!getToken()) { window.location.href = "/login?next=/terrain"; return; }
    setBoot(cachedBoot());
    setOnline(navigator.onLine);
    refreshQueue();
    api("/field/bootstrap").then((b) => { setBoot(b); storeBoot(b); }).catch(() => {});
    api<{ brand: BrandInfo | null }>("/branding").then((b) => setBrand(b.brand)).catch(() => {});
    const up = () => { setOnline(true); sync(); };
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw-terrain.js", { scope: "/terrain" }).catch(() => {});
    return () => { window.removeEventListener("online", up); window.removeEventListener("offline", down); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function enqueue(kind: QueueItem["kind"], payload: any, title: string, photo?: Blob | null) {
    await queue.put({ client_id: newClientId(), kind, payload, photo: photo || null, title, created_at: new Date().toISOString(), status: "pending" });
    await refreshQueue();
    navigator.vibrate?.(40);
    if (navigator.onLine) await sync();
    else flash("Enregistré sur le téléphone : envoi automatique au retour du réseau");
    setTab("home");
  }

  const pending = items.filter((i) => i.status === "pending").length;
  const failed = items.filter((i) => i.status === "failed").length;

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col">
      <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-white/[0.06] bg-void-950/85 px-4 py-3 backdrop-blur-xl">
        {brand ? <div className="min-w-0"><BrandMark brand={brand} /></div> : (
        <div className="flex min-w-0 items-center gap-2.5">
          <Logo className="h-8 w-8 shrink-0" />
          <div className="min-w-0">
            <div className="truncate font-display text-sm font-semibold text-white">{boot?.organization?.name || "Sentinya terrain"}</div>
            <div className="font-mono text-[10px] uppercase tracking-widest text-neon">Terrain</div>
          </div>
        </div>)}
        <button onClick={sync} disabled={!online || syncing}
          className={`chip shrink-0 ${online ? "" : "border-amber-400/40 text-amber-200"}`}>
          <span className={`h-2 w-2 rounded-full ${online ? "bg-neon" : "bg-amber-400"} ${syncing ? "animate-pulse" : ""}`} />
          {online ? (syncing ? "Synchronisation…" : pending ? `${pending} à envoyer` : "En ligne") : `Hors ligne${pending ? ` · ${pending}` : ""}`}
        </button>
      </header>

      <main className="flex-1 space-y-4 px-4 pb-28 pt-4">
        {tab === "home" && <Home boot={boot} pending={pending} failed={failed} go={setTab} />}
        {tab === "sample" && <SampleForm boot={boot} online={online} onSave={enqueue} />}
        {tab === "animals" && <AnimalForm boot={boot} onSave={enqueue} />}
        {tab === "observe" && <ObserveForm boot={boot} onSave={enqueue} />}
        {tab === "queue" && <QueueView items={items} refresh={refreshQueue} sync={sync} online={online} />}
      </main>

      {toast && <div className="fixed inset-x-4 bottom-24 z-40 mx-auto max-w-md rounded-2xl border border-neon/30 bg-void-800/95 px-4 py-3 text-sm text-white shadow-glow animate-fade-up">{toast}</div>}

      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-white/[0.06] bg-void-950/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl">
        <div className="mx-auto grid max-w-md grid-cols-5">
          {([["home", "Accueil", "dashboard"], ["sample", "Prélever", "samples"], ["animals", "Animaux", "breeding"],
            ["observe", "Observer", "surveillance"], ["queue", "Envois", "edge"]] as [Tab, string, string][]).map(([k, label, icon]) => (
            <button key={k} onClick={() => setTab(k)}
              className={`relative flex flex-col items-center gap-1 py-2.5 text-[11px] ${tab === k ? "text-neon" : "text-ink-400"}`}>
              <Icon name={icon} className="h-5 w-5" />
              {label}
              {k === "queue" && pending + failed > 0 && (
                <span className={`absolute right-4 top-1.5 rounded-full px-1.5 text-[10px] font-bold text-void-950 ${failed ? "bg-rose-400" : "bg-neon"}`}>{pending + failed}</span>
              )}
            </button>
          ))}
        </div>
      </nav>
    </div>
  );
}

function Home({ boot, pending, failed, go }: { boot: any; pending: number; failed: number; go: (t: Tab) => void }) {
  if (!boot) return <div className="card text-sm text-ink-400">Première ouverture : connectez-vous une fois au réseau pour charger vos sites et vos animaux.</div>;
  const alerts = boot.alerts || [];
  return (
    <>
      <section>
        <div className="kicker">Bonjour {boot.user?.name?.split(" ")[0]}</div>
        <h1 className="mt-1 font-display text-2xl font-semibold text-white">Votre tournée</h1>
      </section>
      <div className="grid grid-cols-2 gap-3">
        <button className="btn flex-col gap-1 py-5 text-base" onClick={() => go("sample")}>
          <Icon name="samples" className="h-6 w-6" />Nouveau prélèvement
        </button>
        <button className="btn-ghost flex-col gap-1 py-5 text-base" onClick={() => go("observe")}>
          <Icon name="surveillance" className="h-6 w-6" />Signaler un problème
        </button>
      </div>
      {(pending > 0 || failed > 0) && (
        <button onClick={() => go("queue")} className={`w-full rounded-2xl border px-4 py-3 text-left text-sm ${failed ? "border-rose-400/40 bg-rose-500/10 text-rose-100" : "border-amber-400/30 bg-amber-400/10 text-amber-100"}`}>
          {pending > 0 && <>{pending} envoi{pending > 1 ? "s" : ""} en attente de réseau. </>}
          {failed > 0 && <>{failed} refusé{failed > 1 ? "s" : ""} : à corriger.</>}
        </button>
      )}
      <section className="space-y-2">
        <h2 className="label">Alertes et conseils</h2>
        {alerts.length === 0 && <div className="card text-sm text-ink-400">Aucune alerte ouverte.</div>}
        {alerts.map((a: any) => (
          <div key={a.id} className={`card border-l-4 ${a.level === "red" ? "border-l-rose-500" : a.level === "orange" ? "border-l-amber-400" : "border-l-emerald-400"}`}>
            <div className="text-xs text-ink-400">{a.site}</div>
            <div className="font-medium text-white">{a.title}</div>
            {a.recommendations?.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 pl-4 text-sm text-ink-200">{a.recommendations.slice(0, 3).map((r: string) => <li key={r}>{r}</li>)}</ul>
            )}
          </div>
        ))}
      </section>
      <section className="space-y-2">
        <h2 className="label">Mes sites</h2>
        {(boot.sites || []).map((s: any) => (
          <div key={s.id} className="card flex items-center justify-between py-3">
            <div><div className="text-white">{s.name}</div><div className="mono">{sp(s.species)}</div></div>
            <div className="flex items-center gap-2 text-sm"><span className={`h-2.5 w-2.5 rounded-full ${RISK[s.risk_level]}`} />{RISK_LABEL[s.risk_level]} · {Math.round(s.risk_score)}</div>
          </div>
        ))}
      </section>
      <p className="text-center font-mono text-[10px] text-ink-600">Données du {new Date(boot.generated_at).toLocaleString("fr-FR")}</p>
    </>
  );
}

function SampleForm({ boot, online, onSave }: { boot: any; online: boolean; onSave: (k: any, p: any, t: string, photo?: Blob | null) => Promise<void> }) {
  const [scan, setScan] = useState(false);
  const [code, setCode] = useState("");
  const [kit, setKit] = useState<any>(null);
  const [type, setType] = useState("water");
  const [site, setSite] = useState<string>("");
  const [gps, setGps] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [gpsState, setGpsState] = useState<string | null>(null);
  const [photo, setPhoto] = useState<Blob | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [consent, setConsent] = useState(false);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  async function onCode(c: string) {
    setScan(false);
    setCode(c);
    setKit(null);
    if (!online) { setKit({ message: "Hors ligne : le kit sera vérifié à l'envoi." }); return; }
    try {
      const k = await api<any>(`/field/kits/${encodeURIComponent(c)}`);
      setKit(k);
      if (k.suggested_sample_type) setType(k.suggested_sample_type);
    } catch { setKit({ message: "Vérification impossible pour l'instant." }); }
  }
  function locate() {
    if (!navigator.geolocation) { setGpsState("GPS indisponible sur cet appareil"); return; }
    setGpsState("Recherche de la position…");
    navigator.geolocation.getCurrentPosition(
      (p) => { setGps({ lat: p.coords.latitude, lon: p.coords.longitude, acc: Math.round(p.coords.accuracy) }); setGpsState(null); },
      (e) => setGpsState(e.code === 1 ? "Autorisez la localisation pour ce site" : "Position introuvable, réessayez à découvert"),
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 },
    );
  }
  async function onPhoto(f?: File) {
    if (!f) return;
    const b = await shrinkPhoto(f);
    setPhoto(b);
    setPreview(URL.createObjectURL(b));
  }
  async function save() {
    setBusy(true);
    const siteObj = (boot?.sites || []).find((s: any) => String(s.id) === site);
    await onSave("sample", {
      kit_barcode: code || null, sample_type: type, site_id: site ? Number(site) : null,
      latitude: gps?.lat ?? null, longitude: gps?.lon ?? null, accuracy_m: gps?.acc ?? null,
      consent_data_sharing: consent, notes,
    }, `${TYPE_LABEL[type]}${siteObj ? ` · ${siteObj.name}` : ""}${code ? ` · ${code}` : ""}`, photo);
    setBusy(false);
  }
  const blocked = kit && kit.known && kit.usable === false;

  return (
    <div className="space-y-4">
      {scan && <Scanner onCode={onCode} onClose={() => setScan(false)} />}
      <h1 className="font-display text-2xl font-semibold text-white">Nouveau prélèvement</h1>
      <div className="card space-y-3">
        <Field label="1 · Kit">
          <button className="btn-ghost w-full py-3" onClick={() => setScan(true)}>{code ? `Kit ${code} · changer` : "Scanner le code-barres du kit"}</button>
        </Field>
        {kit && <div className={`text-sm ${blocked ? "text-rose-300" : "text-ink-200"}`}>{kit.message}</div>}
      </div>
      <div className="card space-y-3">
        <span className="label">2 · Type de prélèvement</span>
        <div className="grid grid-cols-3 gap-2">
          {(boot?.sample_types || Object.keys(TYPE_LABEL)).map((t: string) => (
            <button key={t} onClick={() => setType(t)}
              className={`rounded-xl border px-2 py-2.5 text-sm ${type === t ? "border-neon/60 bg-neon/10 text-white" : "border-white/[0.08] text-ink-200"}`}>{TYPE_LABEL[t] || t}</button>
          ))}
        </div>
        <Field label="Site">
          <select className="input" value={site} onChange={(e) => setSite(e.target.value)}>
            <option value="">Hors site enregistré</option>
            {(boot?.sites || []).map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
      </div>
      <div className="card space-y-3">
        <span className="label">3 · Position et photo</span>
        <button className="btn-ghost w-full py-3" onClick={locate}>{gps ? "Reprendre la position" : "Relever la position GPS"}</button>
        {gps && <div className="font-mono text-sm text-white">{gps.lat.toFixed(5)}, {gps.lon.toFixed(5)} <span className="text-ink-400">± {gps.acc} m</span></div>}
        {gpsState && <div className="text-sm text-amber-200">{gpsState}</div>}
        <label className="btn-ghost w-full cursor-pointer py-3">
          {photo ? "Reprendre la photo" : "Photographier le prélèvement"}
          <input type="file" accept="image/*" capture="environment" className="hidden" onChange={(e) => onPhoto(e.target.files?.[0])} />
        </label>
        {preview && <img src={preview} alt="Aperçu du prélèvement" className="max-h-52 w-full rounded-xl object-cover" />}
      </div>
      <div className="card space-y-3">
        <Field label="Remarques"><textarea className="input min-h-20" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Bâtiment, lot, observations…" /></Field>
        <label className="flex items-start gap-3 text-sm text-ink-200">
          <input type="checkbox" className="mt-1 h-4 w-4 accent-[#2cf2c0]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          L'éleveur accepte que les données anonymisées soient partagées (revenus reversés).
        </label>
      </div>
      <button className="btn w-full py-4 text-base" disabled={busy || blocked} onClick={save}>{busy ? "Enregistrement…" : "Enregistrer le prélèvement"}</button>
    </div>
  );
}

function AnimalForm({ boot, onSave }: { boot: any; onSave: (k: any, p: any, t: string) => Promise<void> }) {
  const [q, setQ] = useState("");
  const [animal, setAnimal] = useState<any>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [disease, setDisease] = useState("");
  const [outcome, setOutcome] = useState("sick");
  const [busy, setBusy] = useState(false);
  const list = useMemo(() => (boot?.animals || []).filter((a: any) => a.tag.toLowerCase().includes(q.toLowerCase())).slice(0, 30), [boot, q]);
  const fields: [string, string][] = animal?.species === "poultry" ? [["weight_kg", "Poids (kg)"], ["eggs_per_week", "Œufs par semaine"]]
    : [["weight_kg", "Poids (kg)"], ["milk_l_per_day", "Lait (L/jour)"], ["body_condition", "État corporel (1-5)"], ["litter_size", "Taille de portée"]];

  async function save() {
    const traits: Record<string, number> = {};
    for (const [k] of fields) if (vals[k] !== undefined && vals[k] !== "") traits[k] = Number(vals[k]);
    setBusy(true);
    await onSave("traits", { animal_id: animal.id, traits, disease: disease || null, outcome: disease ? outcome : null },
      `${animal.tag} · ${Object.keys(traits).length} mesure${Object.keys(traits).length > 1 ? "s" : ""}${disease ? ` · ${disease}` : ""}`);
    setBusy(false); setAnimal(null); setVals({}); setDisease("");
  }

  if (!animal) return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl font-semibold text-white">Animaux</h1>
      <input aria-label="Rechercher un numéro de boucle" className="input py-3 text-base" placeholder="Rechercher un numéro de boucle" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="space-y-2">
        {list.map((a: any) => (
          <button key={a.id} onClick={() => setAnimal(a)} className="card flex w-full items-center justify-between py-3 text-left">
            <div><div className="font-mono text-white">{a.tag}</div><div className="mono">{sp(a.species)} · {a.sex === "F" ? "femelle" : "mâle"}{a.breed ? ` · ${a.breed}` : ""}</div></div>
            <span className="text-ink-400">›</span>
          </button>
        ))}
        {list.length === 0 && <div className="card text-sm text-ink-400">Aucun animal trouvé.</div>}
      </div>
    </div>
  );
  return (
    <div className="space-y-4">
      <button className="text-sm text-ink-400" onClick={() => setAnimal(null)}>‹ Animaux</button>
      <h1 className="font-display text-2xl font-semibold text-white">{animal.tag}</h1>
      <div className="card space-y-3">
        <span className="label">Mesures du jour</span>
        {fields.map(([k, label]) => (
          <Field key={k} label={label}>
            <input className="input py-3 text-base" inputMode="decimal" type="number" min={0} step="any" placeholder={animal.traits?.[k] != null ? `Dernière valeur : ${animal.traits[k]}` : ""}
              value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
          </Field>
        ))}
      </div>
      <div className="card space-y-3">
        <span className="label">Santé</span>
        <input aria-label="Maladie observée" className="input py-3" placeholder="Maladie observée (facultatif)" value={disease} onChange={(e) => setDisease(e.target.value)} />
        {disease && (
          <div className="grid grid-cols-2 gap-2">
            {[["sick", "Malade"], ["died", "Mort"], ["recovered", "Guéri"], ["exposed_healthy", "Exposé, resté sain"]].map(([k, l]) => (
              <button key={k} onClick={() => setOutcome(k)} className={`rounded-xl border px-2 py-2.5 text-sm ${outcome === k ? "border-neon/60 bg-neon/10 text-white" : "border-white/[0.08] text-ink-200"}`}>{l}</button>
            ))}
          </div>
        )}
      </div>
      <button className="btn w-full py-4 text-base" disabled={busy || (!disease && !Object.values(vals).some((v) => v !== ""))} onClick={save}>Enregistrer</button>
    </div>
  );
}

function ObserveForm({ boot, onSave }: { boot: any; onSave: (k: any, p: any, t: string) => Promise<void> }) {
  const [site, setSite] = useState("");
  const [mortality, setMortality] = useState<boolean | null>(null);
  const [dead, setDead] = useState("");
  const [symptoms, setSymptoms] = useState<string[]>([]);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const toggle = (s: string) => setSymptoms(symptoms.includes(s) ? symptoms.filter((x) => x !== s) : [...symptoms, s]);
  async function save() {
    setBusy(true);
    const name = (boot?.sites || []).find((s: any) => String(s.id) === site)?.name;
    await onSave("observation", { site_id: Number(site), mortality_reported: mortality, dead_animals: dead ? Number(dead) : null, symptoms, notes },
      `Observation · ${name}${mortality ? " · mortalité" : ""}`);
    setBusy(false);
  }
  return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl font-semibold text-white">Signaler un problème</h1>
      <div className="card space-y-3">
        <Field label="Site">
          <select className="input py-3" value={site} onChange={(e) => setSite(e.target.value)}>
            <option value="">Choisir le site</option>
            {(boot?.sites || []).map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
        <span className="label">Mortalité anormale ?</span>
        <div className="grid grid-cols-2 gap-2">
          {[[true, "Oui"], [false, "Non"]].map(([v, l]) => (
            <button key={String(v)} onClick={() => setMortality(v as boolean)} className={`rounded-xl border py-3 ${mortality === v ? (v ? "border-rose-400/60 bg-rose-500/15 text-white" : "border-neon/60 bg-neon/10 text-white") : "border-white/[0.08] text-ink-200"}`}>{l as string}</button>
          ))}
        </div>
        {mortality && <input aria-label="Nombre d'animaux morts" className="input py-3" type="number" min={0} inputMode="numeric" placeholder="Nombre d'animaux morts" value={dead} onChange={(e) => setDead(e.target.value)} />}
      </div>
      <div className="card space-y-3">
        <span className="label">Symptômes</span>
        <div className="flex flex-wrap gap-2">
          {SYMPTOMS.map((s) => (
            <button key={s} onClick={() => toggle(s)} className={`rounded-full border px-3 py-1.5 text-sm ${symptoms.includes(s) ? "border-neon/60 bg-neon/10 text-white" : "border-white/[0.08] text-ink-200"}`}>{s}</button>
          ))}
        </div>
        <textarea aria-label="Remarques" className="input min-h-20" placeholder="Remarques" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <button className="btn w-full py-4 text-base" disabled={busy || !site} onClick={save}>Envoyer le signalement</button>
      <p className="text-center text-xs text-ink-400">Le risque du site est recalculé dès réception ; en cas de doute, appelez votre vétérinaire.</p>
    </div>
  );
}

function QueueView({ items, refresh, sync, online }: { items: QueueItem[]; refresh: () => Promise<void>; sync: () => Promise<void>; online: boolean }) {
  async function drop(id: string) { await queue.remove(id); await refresh(); }
  async function retry(i: QueueItem) { await queue.put({ ...i, status: "pending", error: undefined }); await refresh(); await sync(); }
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-2xl font-semibold text-white">Envois</h1>
        <button className="btn px-4 py-2" disabled={!online || items.length === 0} onClick={sync}>Envoyer</button>
      </div>
      {items.length === 0 && <div className="card text-sm text-ink-400">Tout est synchronisé.</div>}
      {items.map((i) => (
        <div key={i.client_id} className={`card space-y-1 ${i.status === "failed" ? "border-rose-400/30" : ""}`}>
          <div className="flex items-center justify-between gap-2">
            <div className="text-white">{i.title}</div>
            <span className={`chip ${i.status === "failed" ? "text-rose-200" : ""}`}>{i.status === "failed" ? "Refusé" : "En attente"}</span>
          </div>
          <div className="mono">{new Date(i.created_at).toLocaleString("fr-FR")}{i.photo ? " · photo" : ""}</div>
          {i.error && <div className="text-sm text-rose-200">{i.error}</div>}
          {i.status === "failed" && (
            <div className="flex gap-2 pt-1">
              <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => retry(i)}>Réessayer</button>
              <button className="btn-danger px-3 py-1.5 text-xs" onClick={() => drop(i.client_id)}>Supprimer</button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
