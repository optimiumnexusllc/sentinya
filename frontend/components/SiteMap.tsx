"use client";
import type React from "react";
/** Carte des sites sans fond de carte externe : projection équirectangulaire ajustée aux sites, utilisable hors ligne. */
const COLOR: Record<string, string> = { green: "#34d399", orange: "#fbbf24", red: "#fb7185" };

export function SiteMap({ sites, selected, onSelect, height = 360, className = "w-full" }:
  { sites: any[]; selected?: number | null; onSelect?: (id: number) => void; height?: number; className?: string }) {
  const pts = sites.filter((s) => s.latitude != null && s.longitude != null);
  const W = 640, H = height;
  if (!pts.length) return <div className="flex items-center justify-center rounded-2xl border border-white/[0.06] text-sm text-ink-400" style={{ height }}>Aucun site géolocalisé</div>;
  const lats = pts.map((s) => s.latitude), lons = pts.map((s) => s.longitude);
  let [minLat, maxLat, minLon, maxLon] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  const span = Math.max(maxLat - minLat, maxLon - minLon, 0.5);
  const padLat = (span - (maxLat - minLat)) / 2 + span * 0.25, padLon = (span - (maxLon - minLon)) / 2 + span * 0.25;
  minLat -= padLat; maxLat += padLat; minLon -= padLon; maxLon += padLon;
  const kx = W / (maxLon - minLon), ky = H / (maxLat - minLat), k = Math.min(kx, ky);
  const ox = (W - (maxLon - minLon) * k) / 2, oy = (H - (maxLat - minLat) * k) / 2;
  const x = (lon: number) => ox + (lon - minLon) * k, y = (lat: number) => H - (oy + (lat - minLat) * k);
  const step = span > 6 ? 2 : span > 2 ? 1 : 0.5;
  const grid: React.ReactElement[] = [];
  for (let lon = Math.ceil(minLon / step) * step; lon <= maxLon; lon += step)
    grid.push(<g key={`x${lon}`}><line x1={x(lon)} x2={x(lon)} y1={0} y2={H} stroke="rgba(255,255,255,.05)" /><text x={x(lon) + 4} y={H - 6} fill="#56627a" fontSize="12" fontFamily="monospace">{lon.toFixed(1)}°</text></g>);
  for (let lat = Math.ceil(minLat / step) * step; lat <= maxLat; lat += step)
    grid.push(<g key={`y${lat}`}><line y1={y(lat)} y2={y(lat)} x1={0} x2={W} stroke="rgba(255,255,255,.05)" /><text x={6} y={y(lat) - 4} fill="#56627a" fontSize="12" fontFamily="monospace">{lat.toFixed(1)}°</text></g>);
  const order = [...pts].sort((a, b) => (a.risk_score || 0) - (b.risk_score || 0));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" className={`${className} rounded-2xl border border-white/[0.06] bg-void-900/60`} role="img" aria-label="Carte des sites et de leur niveau de risque">
      <defs>
        <radialGradient id="halo"><stop offset="0" stopColor="#fff" stopOpacity=".25" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></radialGradient>
      </defs>
      {grid}
      {order.map((s) => {
        const c = COLOR[s.risk_level] || "#8190a8", cx = x(s.longitude), cy = y(s.latitude);
        const r = 10 + Math.min(10, (s.risk_score || 0) / 8);
        const sel = selected === s.id;
        return (
          <g key={s.id} className="cursor-pointer" onClick={() => onSelect?.(s.id)}>
            {s.risk_level !== "green" && (
              <circle cx={cx} cy={cy} r={r} fill="none" stroke={c} strokeWidth="2">
                <animate attributeName="r" from={r} to={r * 3} dur="2.2s" repeatCount="indefinite" />
                <animate attributeName="opacity" from=".8" to="0" dur="2.2s" repeatCount="indefinite" />
              </circle>
            )}
            <circle cx={cx} cy={cy} r={r * 2.2} fill={c} opacity=".08" />
            <circle cx={cx} cy={cy} r={r} fill={c} fillOpacity=".85" stroke={sel ? "#fff" : "rgba(3,5,10,.9)"} strokeWidth={sel ? 3 : 2} />
            {s.open_alerts > 0 && <text x={cx} y={cy + 4} textAnchor="middle" fontSize="13" fontWeight="700" fill="#03050a">{s.open_alerts}</text>}
            <text x={cx} y={cy + r + 18} textAnchor="middle" fontSize="15" fontWeight="500" fill={sel ? "#fff" : "#c4cfe2"} style={{ paintOrder: "stroke", stroke: "#03050a", strokeWidth: 4 }}>{s.name}</text>
          </g>
        );
      })}
    </svg>
  );
}
