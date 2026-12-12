"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";

type Me = { id: number; email: string; full_name: string; role: string; org_id: number | null };

const NAV = [
  { href: "/dashboard", label: "Tableau de bord" },
  { href: "/agent", label: "Assistant IA" },
  { href: "/samples", label: "Échantillons" },
  { href: "/analyses", label: "Analyses" },
  { href: "/surveillance", label: "Surveillance" },
  { href: "/breeding", label: "Sélection génétique" },
  { href: "/data", label: "Données" },
  { href: "/admin", label: "Console d'administration" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api<Me>("/auth/me").then(setMe).catch(() => router.replace("/login"));
  }, [router]);

  if (!me) return <div className="p-10 text-sm text-ink-400">Chargement…</div>;
  const nav = me.org_id ? NAV : NAV.filter((n) => n.href === "/admin");

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col bg-brand-900 text-brand-50">
        <div className="px-5 py-5">
          <div className="text-lg font-semibold">Sentinya</div>
          <div className="text-xs text-brand-100/70">Intelligence du vivant</div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {nav.map((n) => (
            <Link key={n.href} href={n.href}
              className={`block rounded-lg px-3 py-2 text-sm ${pathname.startsWith(n.href) ? "bg-brand-700 text-white" : "text-brand-100 hover:bg-brand-700/50"}`}>
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="border-t border-brand-700 px-5 py-4 text-xs">
          <div className="font-medium">{me.full_name || me.email}</div>
          <div className="text-brand-100/70">{me.role}</div>
          <button className="mt-2 text-brand-100 underline" onClick={() => { setToken(null); router.push("/login"); }}>Se déconnecter</button>
        </div>
      </aside>
      <main className="flex-1 overflow-x-auto p-8">{children}</main>
    </div>
  );
}
