import { levelClass, levelLabel } from "@/lib/api";

export function Badge({ level }: { level: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${levelClass[level] || "bg-slate-100 text-slate-700"}`}>{levelLabel[level] || level}</span>;
}

export function Status({ value }: { value: string }) {
  const map: Record<string, string> = {
    completed: "bg-emerald-100 text-emerald-800", confirmed: "bg-emerald-100 text-emerald-800", published: "bg-emerald-100 text-emerald-800",
    approved: "bg-emerald-100 text-emerald-800", queued: "bg-slate-100 text-slate-700", running: "bg-sky-100 text-sky-800",
    needs_review: "bg-amber-100 text-amber-800", pending_review: "bg-amber-100 text-amber-800", draft: "bg-slate-100 text-slate-700",
    failed: "bg-red-100 text-red-800", rejected: "bg-red-100 text-red-800", dismissed: "bg-slate-100 text-slate-500", open: "bg-amber-100 text-amber-800",
  };
  const label: Record<string, string> = {
    completed: "Terminé", confirmed: "Confirmée", published: "Publié", approved: "Approuvé", queued: "En file", running: "En cours",
    needs_review: "À relire", pending_review: "À valider", draft: "Brouillon", failed: "Échec", rejected: "Refusé", dismissed: "Écartée", open: "Ouverte",
  };
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${map[value] || "bg-slate-100"}`}>{label[value] || value}</span>;
}

export function Stat({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="card">
      <div className="text-xs font-medium uppercase tracking-wide text-ink-400">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
      {hint && <div className="mt-1 text-xs text-ink-600">{hint}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : null;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="py-6 text-center text-sm text-ink-400">{children}</p>;
}
