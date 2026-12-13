"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { ErrorBox, PageHeader, Tabs } from "@/components/ui";

const LANG: Record<string, string> = { fr: "Français", en: "Anglais", sw: "Swahili", ha: "Haoussa", wo: "Wolof", dyu: "Dioula" };
const EXAMPLES = ["Bonjour, quel est le risque de ma ferme ?", "Habari, hatari ya shamba?", "Kuku wamekufa leo",
  "Sannu, ina son sanin hadari", "Hello, sampling plan please", "Salaam, nanga def"];

export default function MessagingPage() {
  const me = useApi<any>("/auth/me");
  const logs = useApi<any[]>("/messaging/logs");
  const [phone, setPhone] = useState("");
  const [channel, setChannel] = useState<"whatsapp" | "sms" | "voice">("whatsapp");
  const [text, setText] = useState("");
  const [thread, setThread] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (me.data?.phone) setPhone(me.data.phone); }, [me.data]);

  async function savePhone() {
    try { await api("/messaging/phone", { method: "PUT", json: { phone } }); me.reload(); setError(null); }
    catch (e: any) { setError(e.message); }
  }

  async function send(t: string) {
    if (!t.trim()) return;
    setThread((x) => [...x, { me: true, text: t, channel }]);
    setText("");
    try {
      const r = await api<any>("/messaging/simulate", { method: "POST", json: { channel, text: t } });
      setThread((x) => [...x, { me: false, text: r.reply, lang: r.language, intent: r.intent, channel }]);
      logs.reload();
    } catch (e: any) { setError(e.message); }
  }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 4" title="WhatsApp, SMS et voix"
        subtitle="L'éleveur écrit ou parle dans sa langue ; Sentinya comprend l'intention (risque, mortalité, prélèvement, aide) et répond dans la même langue, au format du canal." />
      <ErrorBox error={error} />
      <div className="grid gap-6 xl:grid-cols-[1fr_1.2fr]">
        <section className="card space-y-4">
          <h2 className="h2">Numéro de l&apos;utilisateur</h2>
          <div className="flex gap-2"><input aria-label="Numéro de l'utilisateur" className="input" placeholder="+2250700000000" value={phone} onChange={(e) => setPhone(e.target.value)} />
            <button className="btn-ghost" onClick={savePhone}>Enregistrer</button></div>
          <div>
            <div className="label">Langues reconnues</div>
            <div className="flex flex-wrap gap-2">{Object.entries(LANG).map(([k, v]) => <span key={k} className="chip">{v}<span className="mono">{k}</span></span>)}</div>
            <p className="mt-2 text-xs text-ink-400">Réponses rédigées en français, anglais, swahili et haoussa. Wolof et dioula : traduction par le modèle IA lorsqu&apos;il est activé. Traductions à faire relire par des locuteurs natifs.</p>
          </div>
          <div>
            <div className="label">Essayez</div>
            <div className="flex flex-wrap gap-2">{EXAMPLES.map((e) => <button key={e} className="btn-ghost text-xs" onClick={() => send(e)} disabled={!me.data?.phone}>{e}</button>)}</div>
          </div>
        </section>
        <section className="card flex h-[520px] flex-col !p-0">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3">
            <div><div className="text-sm font-semibold text-white">Simulateur</div><div className="mono">{me.data?.phone || "numéro non enregistré"}</div></div>
            <Tabs value={channel} onChange={setChannel} items={[["whatsapp", "WhatsApp"], ["sms", "SMS"], ["voice", "Voix"]]} />
          </div>
          <div className="flex-1 space-y-3 overflow-y-auto bg-[radial-gradient(circle_at_top,rgba(44,242,192,.05),transparent)] p-5">
            {thread.map((m, i) => (
              <div key={i} className={`flex ${m.me ? "justify-end" : ""}`}>
                <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${m.me ? "rounded-br-sm bg-gradient-to-r from-neon/90 to-cyan-glow/90 text-void-950" : "rounded-bl-sm border border-white/10 bg-white/[0.05] text-ink-50"}`}>
                  {m.channel === "voice" && m.me && <span className="mr-1">🎙</span>}{m.text}
                  {!m.me && <div className="mt-1 font-mono text-[10px] text-ink-400">{LANG[m.lang] || m.lang} · {m.intent}</div>}
                </div>
              </div>
            ))}
            {!thread.length && <p className="pt-20 text-center text-sm text-ink-600">Envoyez un message pour voir la réponse de Sentinya.</p>}
          </div>
          <form className="flex gap-2 border-t border-white/[0.06] p-3" onSubmit={(e) => { e.preventDefault(); send(text); }}>
            <input aria-label="Message" className="input" placeholder={channel === "voice" ? "Transcription du message vocal…" : "Votre message…"} value={text} onChange={(e) => setText(e.target.value)} />
            <button className="btn" disabled={!me.data?.phone}>Envoyer</button>
          </form>
        </section>
      </div>
      <section className="card">
        <h2 className="h2 mb-3">Journal des messages</h2>
        <table className="table">
          <thead><tr><th>Date</th><th>Sens</th><th>Canal</th><th>Langue</th><th>Intention</th><th>Texte</th></tr></thead>
          <tbody>{(logs.data || []).slice(0, 12).map((l) => (
            <tr key={l.id}><td className="mono">{new Date(l.created_at).toLocaleString("fr-FR")}</td><td>{l.direction === "in" ? "↘ reçu" : "↗ envoyé"}</td>
              <td>{l.channel}</td><td>{LANG[l.language] || l.language}</td><td>{l.intent}</td><td className="max-w-lg text-xs">{l.text}</td></tr>
          ))}</tbody>
        </table>
      </section>
    </div>
  );
}
