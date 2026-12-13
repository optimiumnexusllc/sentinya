"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/components/useApi";
import { ErrorBox, Kpi, Notice, PageHeader } from "@/components/ui";

export default function FederationPage() {
  const status = useApi<any>("/federation/status");
  const [me, setMe] = useState<any>(null);
  const [nodes, setNodes] = useState<any[]>([]);
  const [result, setResult] = useState<any>(null);
  const [query, setQuery] = useState("sample_counts");
  const [error, setError] = useState<string | null>(null);
  const org = useApi<any>(me?.org_id ? "/auth/organization" : null);

  useEffect(() => {
    api("/auth/me").then((u: any) => {
      setMe(u);
      if (u.role === "platform_admin") api<any[]>("/federation/nodes").then(setNodes).catch(() => {});
    });
  }, []);

  async function fanout() {
    try { setResult(await api("/federation/fanout", { method: "POST", json: { query, days: 365 } })); setError(null); }
    catch (e: any) { setError(e.message); }
  }

  const admin = me?.role === "platform_admin";
  return (
    <div className="space-y-6">
      <PageHeader kicker="Fonctionnalité 10" title="Déploiement souverain et fédéré"
        subtitle="Chaque pays ou institut peut héberger son propre nœud Sentinya. Les données restent sur place ; seules des statistiques agrégées, signées et anonymisées circulent entre nœuds." />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <div className="card"><div className="label">Ce nœud</div><div className="font-display text-xl text-white">{status.data?.node_id}</div><div className="mono">région {status.data?.region}</div></div>
        <div className="card"><div className="label">Résidence des données</div><div className="font-display text-xl text-white">{status.data?.enforce_residency ? "Stricte" : "Souple"}</div><div className="mono">{status.data?.enforce_residency ? "écriture refusée hors région" : "configurable par nœud"}</div></div>
        <div className="card"><div className="label">Fédération</div><div className="font-display text-xl text-white">{status.data?.federation_enabled ? "Active" : "Non configurée"}</div><div className="mono">requêtes HMAC, anti-rejeu 5 min</div></div>
        {org.data ? <div className="card"><div className="label">Votre région de données</div><div className="font-display text-xl text-white">{org.data.data_region}</div><div className="mono">organisation {org.data.country}</div></div>
          : <Kpi label="Nœuds partenaires" value={nodes.length} accent="violet" />}
      </div>
      <section className="card">
        <h2 className="h2 mb-4">Principe</h2>
        <div className="grid gap-4 md:grid-cols-4">
          {[["1. Requête signée", "Le coordinateur signe la question (HMAC-SHA256, horodatée)."], ["2. Calcul sur place", "Chaque nœud calcule sur ses propres données, sans les déplacer."],
            ["3. Agrégats k-anonymes", "Seuls des comptes d'au moins 3 sites ou échantillons sont renvoyés."], ["4. Fusion", "Le coordinateur additionne les agrégats ; un nœud injoignable n'arrête rien."]].map(([t, d], i) => (
            <div key={t} className="relative rounded-xl border border-white/[0.06] bg-white/[0.02] p-4" style={{ animationDelay: `${i * 80}ms` }}>
              <div className="font-display text-sm font-semibold text-neon">{t}</div><div className="mt-1 text-sm text-ink-400">{d}</div>
            </div>
          ))}
        </div>
      </section>
      {admin ? (
        <div className="grid gap-6 xl:grid-cols-2">
          <section className="card">
            <h2 className="h2 mb-3">Nœuds partenaires</h2>
            <table className="table"><thead><tr><th>Nœud</th><th>Région</th><th>URL</th><th>Dernier contact</th></tr></thead>
              <tbody>{nodes.map((n) => <tr key={n.id}><td className="text-white">{n.name}</td><td>{n.region}</td><td className="mono">{n.url}</td><td>{n.last_seen_at ? new Date(n.last_seen_at).toLocaleString("fr-FR") : "—"}</td></tr>)}</tbody></table>
          </section>
          <section className="card space-y-3">
            <h2 className="h2">Requête fédérée</h2>
            <div className="flex gap-2"><select aria-label="Requête fédérée" className="input" value={query} onChange={(e) => setQuery(e.target.value)}>
              <option value="sample_counts">Échantillons partageables par pays et type</option><option value="detection_counts">Détections par pays et cible</option></select>
              <button className="btn" onClick={fanout}>Interroger</button></div>
            <ErrorBox error={error} />
            {result && (<>
              <table className="table"><thead><tr><th>Clé</th><th>Nombre</th></tr></thead>
                <tbody>{result.rows.map((r: any, i: number) => <tr key={i}><td>{r.key.join(" · ")}</td><td className="font-mono text-white">{r.count}</td></tr>)}</tbody></table>
              <div className="mono">Nœuds ayant répondu : {result.nodes.join(", ")} · groupes masqués : {result.suppressed}</div>
              {result.errors.map((e: any, i: number) => <Notice key={i} tone="amber">{e.node} : {e.error}</Notice>)}
            </>)}
          </section>
        </div>
      ) : <Notice>Vos données sont hébergées dans la région « {org.data?.data_region} ». Elles ne quittent jamais ce nœud : seules des statistiques agrégées et anonymisées peuvent être partagées.</Notice>}
    </div>
  );
}
