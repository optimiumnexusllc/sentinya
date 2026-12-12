"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, login, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ email: "", password: "", full_name: "", organization_name: "", country: "FR", organization_kind: "laboratory" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(form.email, form.password);
      else {
        const r = await api<{ access_token: string }>("/auth/register", { method: "POST", json: form });
        setToken(r.access_token);
      }
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-900 to-brand-600 p-6">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl">
        <div className="mb-6">
          <div className="text-2xl font-semibold text-brand-700">Sentinya</div>
          <div className="text-sm text-ink-600">The early-warning intelligence for life</div>
        </div>
        <form onSubmit={submit} className="space-y-3">
          {mode === "register" && (
            <>
              <div><label className="label">Organisation</label><input className="input" required value={form.organization_name} onChange={set("organization_name")} /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><label className="label">Type</label>
                  <select className="input" value={form.organization_kind} onChange={set("organization_kind")}>
                    <option value="laboratory">Laboratoire</option><option value="farm">Élevage</option>
                    <option value="cooperative">Coopérative</option><option value="public_health">Santé publique</option>
                    <option value="company">Entreprise</option>
                  </select></div>
                <div><label className="label">Pays (code ISO)</label><input className="input" maxLength={2} value={form.country} onChange={set("country")} /></div>
              </div>
              <div><label className="label">Nom complet</label><input className="input" required value={form.full_name} onChange={set("full_name")} /></div>
            </>
          )}
          <div><label className="label">E-mail</label><input className="input" type="email" required value={form.email} onChange={set("email")} /></div>
          <div><label className="label">Mot de passe</label><input className="input" type="password" required minLength={8} value={form.password} onChange={set("password")} /></div>
          {error && <p className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</p>}
          <button className="btn w-full" disabled={busy}>{mode === "login" ? "Se connecter" : "Créer mon espace"}</button>
        </form>
        <button className="mt-4 text-sm text-brand-600 hover:underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "Créer un compte" : "J'ai déjà un compte"}
        </button>
        <p className="mt-6 text-xs text-ink-400">Démo : demo@sentinya.io / Demo2026! (après `python -m app.seed`)</p>
      </div>
    </main>
  );
}
