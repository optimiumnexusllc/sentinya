"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";

type Msg = { role: "user" | "agent"; text: string; agent?: string; needs_human?: boolean; mode?: string; steps?: any[] };

const EXAMPLES = [
  "Comment prélever dans mes bassins de crevettes ?",
  "Quel est le risque de mes élevages ?",
  "Explique le résultat de ma dernière analyse",
  "Propose les meilleurs accouplements pour mes chèvres",
  "Quels jeux de données puis-je vendre ?",
  "Vérifie la conformité de mes échantillons",
];

export default function AgentPage() {
  const info = useApi<any>("/agents");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(message: string) {
    if (!message.trim()) return;
    setMsgs((m) => [...m, { role: "user", text: message }]);
    setText("");
    setBusy(true);
    try {
      const r = await api<any>("/agents/chat", { method: "POST", json: { message } });
      setMsgs((m) => [...m, { role: "agent", text: r.answer, agent: r.agent, needs_human: r.needs_human, mode: r.mode, steps: r.steps }]);
    } catch (e: any) {
      setMsgs((m) => [...m, { role: "agent", text: `Erreur : ${e.message}` }]);
    } finally {
      setBusy(false);
    }
  }

  const titles: Record<string, string> = Object.fromEntries((info.data?.agents || []).map((a: any) => [a.name, a.title]));

  return (
    <div className="mx-auto flex h-[calc(100vh-4rem)] max-w-4xl flex-col">
      <div className="mb-4">
        <div className="kicker mb-2">9 agents · orchestrateur</div>
        <h1 className="h1">Assistant IA</h1>
        <p className="text-sm text-ink-600">
          {info.data?.agents?.length ?? "…"} agents spécialisés · mode {info.data?.llm_enabled ? `IA (${info.data.model})` : "hors ligne (règles)"} ·
          les décisions sensibles passent par une validation humaine.
        </p>
      </div>
      <div className="card flex-1 space-y-4 overflow-y-auto">
        {!msgs.length && (
          <div className="grid gap-2 sm:grid-cols-2">
            {EXAMPLES.map((e) => <button key={e} className="btn-ghost justify-start text-left" onClick={() => send(e)}>{e}</button>)}
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={m.role === "user" ? "flex justify-end" : ""}>
            <div className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-4 py-3 text-sm ${m.role === "user" ? "rounded-br-sm bg-gradient-to-r from-neon to-cyan-glow text-void-950" : "rounded-bl-sm border border-white/10 bg-white/[0.05] text-ink-50"}`}>
              {m.agent && <div className="mb-1 text-xs font-medium text-neon">{titles[m.agent] || m.agent}{m.mode === "llm" ? " · IA" : ""}</div>}
              {m.text}
              {m.needs_human && <div className="mt-2 rounded border border-amber-400/30 bg-amber-400/10 px-2 py-1 text-xs text-amber-200">Transmis pour validation humaine</div>}
              {m.steps && <details className="mt-2 text-xs text-ink-400"><summary>Étapes de l'agent</summary>{m.steps.map((s, j) => <div key={j}>{JSON.stringify(s)}</div>)}</details>}
            </div>
          </div>
        ))}
        {busy && <div className="text-sm text-ink-400">L'agent travaille…</div>}
      </div>
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input aria-label="Question à l'assistant" className="input" placeholder="Votre question…" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn" disabled={busy}>Envoyer</button>
      </form>
    </div>
  );
}
