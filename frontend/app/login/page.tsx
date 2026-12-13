"use client";
import { useEffect, useState } from "react";
import { BrandInfo, BrandMark } from "@/components/Brand";
import { API_URL } from "@/lib/api";
import { useRouter } from "next/navigation";
import { api, login, setToken } from "@/lib/api";
import { Logo } from "@/components/icons";

const FEATURES = [
  ["Agent hors ligne", "Analyse à côté du séquenceur, sans Internet"],
  ["Fiabilité certifiée", "Chaque résultat noté, signé, rejouable"],
  ["Réseau One Health", "Alerte précoce régionale anonymisée"],
  ["WhatsApp, SMS, voix", "En français, anglais, swahili, haoussa…"],
  ["Passeport de données", "Consentement tracé, contributeurs payés"],
  ["Souveraineté", "Les données restent dans leur pays"],
];

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ email: "", password: "", full_name: "", organization_name: "", country: "FR", organization_kind: "laboratory" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [brand, setBrand] = useState<BrandInfo | null>(null);
  const [ref, setRef] = useState<string | null>(null);
  useEffect(() => {
    const code = new URLSearchParams(window.location.search).get("ref");
    if (!code) return;
    fetch(`${API_URL}/api/public/brand/${encodeURIComponent(code)}`).then((r) => (r.ok ? r.json() : null)).then((b) => {
      if (b) { setBrand(b); setRef(b.referral_code); setMode("register"); }
    }).catch(() => {});
  }, []);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(form.email, form.password);
      else setToken((await api<{ access_token: string }>("/auth/register", { method: "POST", json: { ...form, referral_code: ref } })).access_token);
      const next = new URLSearchParams(window.location.search).get("next");
      router.push(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative grid min-h-screen overflow-hidden lg:grid-cols-[1.15fr_1fr]">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <section className="relative hidden flex-col justify-between p-12 lg:flex">
        <div className="flex items-center gap-3"><Logo className="h-10 w-10" /><span className="font-display text-xl font-semibold">Sentinya</span></div>
        <div className="relative">
          <div className="absolute -left-16 -top-24 h-80 w-80 rounded-full bg-neon/20 blur-3xl" />
          <div className="absolute left-40 top-10 h-72 w-72 rounded-full bg-violet-glow/20 blur-3xl" />
          <div className="kicker relative mb-4">Plateforme agentique de bioinformatique</div>
          <h1 className="relative font-display text-6xl font-semibold leading-[1.02] tracking-tight">
            The early-warning<br /><span className="gradient-text">intelligence for life.</span>
          </h1>
          <p className="relative mt-5 max-w-xl text-lg text-ink-200">
            De l&apos;échantillon à la décision : surveillance des élevages, sélection génétique et données biologiques de confiance, pilotées par des agents IA sous contrôle humain.
          </p>
          <div className="relative mt-10 grid max-w-2xl grid-cols-2 gap-3">
            {FEATURES.map(([t, d], i) => (
              <div key={t} className="card !p-4" style={{ animationDelay: `${i * 80}ms` }}>
                <div className="text-sm font-semibold text-white">{t}</div>
                <div className="text-xs text-ink-400">{d}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="mono">© OPTIMIUM NEXUS LLC · Sentinya</div>
      </section>
      <section className="relative flex items-center justify-center p-6">
        <div className="card-glow w-full max-w-md !p-8">
          {brand ? (
            <div className="mb-6 rounded-2xl border p-4" style={{ borderColor: `${brand.primary_color}55`, background: `${brand.primary_color}12` }}>
              <BrandMark brand={brand} />
              {brand.tagline && <p className="mt-2 text-sm text-ink-200">{brand.tagline}</p>}
              <p className="mt-1 font-mono text-[11px] text-ink-400">Code partenaire {brand.referral_code} appliqué à votre inscription</p>
            </div>
          ) : <div className="mb-6 lg:hidden"><Logo className="h-10 w-10" /></div>}
          <div className="kicker mb-2">{mode === "login" ? "Connexion" : "Nouvel espace"}</div>
          <h2 className="mb-6 font-display text-2xl font-semibold">{mode === "login" ? "Bon retour parmi nous" : "Créer votre organisation"}</h2>
          <form onSubmit={submit} className="space-y-3">
            {mode === "register" && (
              <>
                <div><label className="block"><span className="label">Organisation</span><input className="input" required value={form.organization_name} onChange={set("organization_name")} /></label></div>
                <div className="grid grid-cols-2 gap-3">
                  <div><label className="block"><span className="label">Type</span>
                    <select className="input" value={form.organization_kind} onChange={set("organization_kind")}>
                      <option value="laboratory">Laboratoire</option><option value="farm">Élevage</option><option value="cooperative">Coopérative</option>
                      <option value="public_health">Santé publique</option><option value="company">Entreprise</option>
                    </select></label></div>
                  <div><label className="block"><span className="label">Pays (ISO)</span><input className="input" maxLength={2} value={form.country} onChange={set("country")} /></label></div>
                </div>
                <div><label className="block"><span className="label">Nom complet</span><input className="input" required value={form.full_name} onChange={set("full_name")} /></label></div>
              </>
            )}
            <div><label className="block"><span className="label">E-mail</span><input className="input" type="email" required value={form.email} onChange={set("email")} /></label></div>
            <div><label className="block"><span className="label">Mot de passe</span><input className="input" type="password" required minLength={8} value={form.password} onChange={set("password")} /></label></div>
            {error && <p className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-2 text-sm text-rose-200">{error}</p>}
            <button className="btn w-full !py-2.5" disabled={busy}>{busy ? "Connexion…" : mode === "login" ? "Se connecter" : "Créer mon espace"}</button>
          </form>
          <button className="mt-4 text-sm text-neon hover:underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "Créer un compte" : "J'ai déjà un compte"}
          </button>
          <p className="mt-6 border-t border-white/[0.06] pt-4 font-mono text-[11px] text-ink-600">Démo : demo@sentinya.io · vet@sentinya.io · admin@sentinya.io — Demo2026!</p>
        </div>
      </section>
    </main>
  );
}
