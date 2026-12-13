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

  async function revoke(id: number) {
    if (!window.confirm("Révoquer ce poste ? Il ne pourra plus synchroniser.")) return;
    await api(`/edge/devices/${id}`, { method: "DELETE" });
    devices.reload();
  }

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
            <thead><tr><th>Poste</th><th>Analyses synchronisées</th><th>Dernière synchro</th><th>État</th><th></th></tr></thead>
            <tbody>{list.map((d) => (
              <tr key={d.id}><td className="text-white">{d.name} <span className="mono">#{d.id}</span></td><td className="font-mono">{d.records_synced}</td>
                <td>{d.last_sync_at ? new Date(d.last_sync_at).toLocaleString("fr-FR") : "jamais"}</td>
                <td>{d.active ? <span className="chip">Actif</span> : <span className="chip text-rose-200">Révoqué</span>}</td>
                <td className="text-right">{d.active && <button className="btn-danger px-2 py-1 text-xs" onClick={() => revoke(d.id)}>Révoquer</button>}</td></tr>
            ))}</tbody>
          </table>
          {!list.length && <Empty>Aucun poste. Enregistrez votre premier portable de terrain.</Empty>}
        </section>
        <form onSubmit={register} className="card space-y-3">
          <h2 className="h2">Enregistrer un poste</h2>
          <input aria-label="Nom du poste" className="input" placeholder="Ex. Portable MinION — Ferme A" required value={name} onChange={(e) => setName(e.target.value)} />
          <button className="btn w-full">Générer la clé du poste</button>
          <ErrorBox error={error} />
          {key && <Notice>Poste <b>#{key.id}</b>, clé affichée une seule fois :<br /><code className="break-all font-mono text-xs text-white">{key.device_key}</code>
            <div className="mt-2 text-xs text-ink-400">Recopiez l'identifiant et la clé dans l'application de bureau (onglet « Serveur et synchronisation »).</div></Notice>}
        </form>
      </div>
      <section className="card grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <div className="space-y-3">
          <div className="kicker">Application de bureau</div>
          <h2 className="h2">Un laboratoire complet, sans Internet</h2>
          <ol className="list-decimal space-y-1.5 pl-5 text-sm text-ink-200">
            <li>Installez Python 3.11 ou plus récent sur le portable du séquenceur.</li>
            <li>Copiez le dossier <code className="font-mono text-neon">edge/</code> du dépôt (avec <code className="font-mono">backend/app/science</code> et <code className="font-mono">pipelines/</code>).</li>
            <li>Double-cliquez <code className="font-mono text-neon">lancer-sentinya-edge.bat</code> (Windows) ou lancez <code className="font-mono text-neon">lancer-sentinya-edge.sh</code> (macOS, Linux).</li>
            <li>Déposez un FASTQ : contrôle qualité, détections, risque et rapport sont calculés sur place.</li>
            <li>Dès que le réseau revient : « Synchroniser maintenant ». La clé du poste ne périme pas ; révoquez-la ici en cas de perte.</li>
          </ol>
        </div>
        <div>
        <h2 className="h2 mb-3">Ligne de commande</h2>
        <pre className="overflow-x-auto rounded-xl border border-white/[0.06] bg-void-900/80 p-4 font-mono text-xs leading-relaxed text-ink-200">{`# 1. Analyse sans réseau, à côté du séquenceur
python edge/sentinya_edge.py analyze --fastq run.fastq.gz --species poultry \\
    --classification classification.tsv --sample-code TERRAIN-001 --sample-type water --lat 7.69 --lon -5.03

# 2. Liste de la file locale
python edge/sentinya_edge.py list

# 3. Synchronisation dès que le réseau revient (idempotente)
python edge/sentinya_edge.py sync --api https://votre-serveur --token $JETON --device-id 1 --device-key edge_...

# Application de bureau (interface graphique locale)
python edge/sentinya_edge.py app`}</pre>
        </div>
      </section>
    </div>
  );
}
