"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { Icon, Logo } from "@/components/icons";
import { BrandInfo, BrandMark } from "@/components/Brand";

type Me = { id: number; email: string; full_name: string; role: string; org_id: number | null };

const GROUPS: { title: string; items: [string, string, string][] }[] = [
  { title: "Pilotage", items: [["/dashboard", "Tableau de bord", "dashboard"], ["/agent", "Assistant IA", "agent"], ["/facturation", "Facturation", "insurance"]] },
  { title: "Terrain", items: [["/terrain", "Application mobile", "mobile"], ["/samples", "Échantillons", "samples"], ["/analyses", "Analyses et fiabilité", "analyses"],
    ["/edge", "Agent hors ligne", "edge"], ["/messaging", "WhatsApp, SMS, voix", "messaging"]] },
  { title: "Santé animale", items: [["/surveillance", "Surveillance", "surveillance"], ["/declarations", "Déclarations", "declarations"],
    ["/onehealth", "Réseau One Health", "onehealth"], ["/insurance", "Assurance et financement", "insurance"]] },
  { title: "Génétique", items: [["/breeding", "Sélection et résistance", "breeding"]] },
  { title: "Données et écosystème", items: [["/data", "Mes données et revenus", "data"], ["/portail", "Portail de données", "portal"], ["/partenaires", "Portail partenaires", "partner"], ["/marketplace", "Pipelines et agents", "marketplace"],
    ["/federation", "Souveraineté", "federation"]] },
  { title: "Administration", items: [["/admin", "Console", "admin"], ["/admin/paiements", "Paiements et versements", "insurance"]] },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [node, setNode] = useState<any>(null);
  const [ai, setAi] = useState<any>(null);
  const [now, setNow] = useState<string>("");
  const [menu, setMenu] = useState(false);
  const [brand, setBrand] = useState<BrandInfo | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api<Me>("/auth/me").then(setMe).catch(() => router.replace("/login"));
    api("/federation/status").then(setNode).catch(() => {});
    api("/agents").then(setAi).catch(() => {});
    api<{ brand: BrandInfo | null }>("/branding").then((b) => setBrand(b.brand)).catch(() => {});
    const t = setInterval(() => setNow(new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })), 1000);
    return () => clearInterval(t);
  }, [router]);

  useEffect(() => setMenu(false), [pathname]);
  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menu]);

  if (!me) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="relative h-16 w-16"><Logo className="h-16 w-16 animate-float" /></div>
      </div>
    );
  }
  const groups = me.org_id ? GROUPS : GROUPS.filter((g) => g.title === "Administration" || g.title === "Données et écosystème");

  return (
    <div className="flex min-h-screen">
      {menu && <div aria-hidden="true" className="no-print fixed inset-0 z-30 bg-black/60 backdrop-blur-sm lg:hidden" onClick={() => setMenu(false)} />}
      <aside className={`no-print fixed inset-y-0 left-0 z-40 flex h-screen w-64 shrink-0 flex-col border-r border-white/[0.06] bg-void-900/95 backdrop-blur-xl transition-transform lg:sticky lg:top-0 lg:translate-x-0 lg:bg-void-900/70 ${menu ? "translate-x-0" : "-translate-x-full"}`}>
        <Link href="/dashboard" className="block px-5 py-5">
          {brand ? <BrandMark brand={brand} /> : (
            <div className="flex items-center gap-3">
              <Logo className="h-9 w-9" />
              <div>
                <div className="font-display text-lg font-semibold tracking-tight text-white">Sentinya</div>
                <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-neon">Life intelligence</div>
              </div>
            </div>
          )}
        </Link>
        <nav className="flex-1 space-y-3 overflow-y-auto px-3 pb-3">
          {groups.map((g) => (
            <div key={g.title}>
              <div className="px-3 pb-1.5 font-mono text-[10px] uppercase tracking-[0.2em] text-ink-600">{g.title}</div>
              {g.items.map(([href, label, icon]) => {
                const best = groups.flatMap((x) => x.items.map((i) => i[0])).filter((h) => pathname === h || pathname.startsWith(h + "/"))
                  .sort((a, b) => b.length - a.length)[0];
                const active = best === href;
                return (
                  <Link key={href} href={href}
                    className={`group relative flex items-center gap-3 rounded-xl px-3 py-1.5 text-sm transition ${active
                      ? "bg-gradient-to-r from-neon/15 to-transparent text-white" : "text-ink-400 hover:bg-white/[0.04] hover:text-white"}`}>
                    {active && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-neon shadow-glow" />}
                    <Icon name={icon} className={`h-4 w-4 ${active ? "text-neon" : "text-ink-600 group-hover:text-ink-200"}`} />
                    {label}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="border-t border-white/[0.06] px-5 py-4 text-xs">
          <div className="font-medium text-white">{me.full_name || me.email}</div>
          <div className="font-mono text-[10px] uppercase tracking-widest text-ink-600">{me.role}</div>
          <button className="mt-2 text-ink-400 underline-offset-4 hover:text-neon hover:underline" onClick={() => { setToken(null); router.push("/login"); }}>
            Se déconnecter
          </button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-white/[0.06] bg-void-950/60 px-4 py-3 backdrop-blur-xl sm:px-8">
          <div className="flex min-w-0 items-center gap-2 overflow-x-auto">
            <button className="btn-ghost shrink-0 px-2.5 py-1.5 lg:hidden" aria-label="Ouvrir le menu" onClick={() => setMenu(true)}>
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 7h16M4 12h16M4 17h16" strokeLinecap="round" /></svg>
            </button>
            <span className="chip shrink-0"><span className="relative flex h-2 w-2"><span className="absolute h-full w-full rounded-full bg-neon animate-pulse-ring" /><span className="relative h-2 w-2 rounded-full bg-neon" /></span>Plateforme en ligne</span>
            {node && <span className="chip hidden shrink-0 md:inline-flex">Nœud <b className="text-white">{node.node_id}</b> · région {node.region}</span>}
            {ai && <span className="chip hidden shrink-0 md:inline-flex">IA {ai.llm_enabled ? <b className="text-neon">{ai.model}</b> : <b className="text-white">mode hors ligne</b>} · {ai.agents?.length} agents</span>}
          </div>
          <div className="shrink-0 font-mono text-xs text-ink-400">{now}</div>
        </header>
        <main className="relative flex-1 px-4 py-6 sm:px-8 sm:py-8">
          <div className="grid-bg pointer-events-none absolute inset-0 -z-10" />
          {children}
        </main>
      </div>
    </div>
  );
}
