"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { Empty, ErrorBox, Kpi, Notice, PageHeader } from "@/components/ui";

export default function EdgePage() {
  const devices = useApi<any[]>("/edge/devices");
  const [name, setName] = useState("");
  const [key, setKey] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const list = devices.data || [];

  async function register(e: React.FormEvent) {
    e.preventDefault();
    try {
      setKey(await api("/edge/devices", { method: "POST", json: { name } }));
      setName("");
      devices.reload();
    } catch (err: any) { setError(err.message); }
  }

  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 1" title="Agent embarqué hors ligne"
        subtitle="Sentinya Edge analyse, interprète et estime le risque sur un portable posé à côté du séquenceur, sans Internet. Les résultats sont synchronisés dès que le réseau revient, sans doublon." />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label="Postes de terrain" value={list.length} />
        <Kpi label="Analyses synchronisées" value={list.reduce((a, d) => a + d.records_synced, 0)} accent="cyan" delay={60} />
        <Kpi label="Mode de calcul" value={100} suffix="% local" accent="violet" delay={120} hint="QC, détections, risque, rapport" />
        <Kpi label="Connexion requise" value={0} suffix="pendant l'analyse" accent="amber" delay={180} />
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <h2 className="h2 mb-3">Postes enregistrés</h2>
          <table className="table">
            <thead><tr><th>Poste</th><th>Analyses synchronisées</th><th>Dernière synchro</th><th>Créé le</th></tr></thead>
            <tbody>{list.map((d) => (
              <tr key={d.id}><td className="text-white">{d.name} <span className="mono">#{d.id}</span></td><td className="font-mono">{d.records_synced}</td>
                <td>{d.last_sync_at ? new Date(d.last_sync_at).toLocaleString("fr-FR") : "jamais"}</td><td>{new Date(d.created_at).toLocaleDateString("fr-FR")}</td></tr>
            ))}</tbody>
          </table>
          {!list.length && <Empty>Aucun poste. Enregistrez votre premier portable de terrain.</Empty>}
        </section>
        <form onSubmit={register} className="card space-y-3">
          <h2 className="h2">Enregistrer un poste</h2>
          <input className="input" placeholder="Ex. Portable MinION — Ferme A" required value={name} onChange={(e) => setName(e.target.value)} />
          <button className="btn w-full">Générer la clé du poste</button>
          <ErrorBox error={error} />
          {key && <Notice>Clé du poste #{key.id} (affichée une seule fois) :<br /><code className="break-all font-mono text-xs text-white">{key.device_key}</code></Notice>}
        </form>
      </div>
      <section className="card">
        <h2 className="h2 mb-3">Utilisation sur le terrain</h2>
        <pre className="overflow-x-auto rounded-xl border border-white/[0.06] bg-void-900/80 p-4 font-mono text-xs leading-relaxed text-ink-200">{`# 1. Analyse sans réseau, à côté du séquenceur
python edge/sentinya_edge.py analyze --fastq run.fastq.gz --species poultry \\
    --classification classification.tsv --sample-code TERRAIN-001 --sample-type water --lat 7.69 --lon -5.03

# 2. Liste de la file locale
python edge/sentinya_edge.py list

# 3. Synchronisation dès que le réseau revient (idempotente)
python edge/sentinya_edge.py sync --api https://votre-serveur --token $JETON --device-id 1 --device-key edge_...`}</pre>
      </section>
    </div>
  );
}
