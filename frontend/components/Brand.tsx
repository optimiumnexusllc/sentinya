"use client";
/** Bandeau de marque blanche d'un partenaire : son nom, son logo et ses couleurs, « propulsé par Sentinya ». */
export type BrandInfo = { name: string; tagline?: string; primary_color: string; accent_color: string; logo_url?: string | null; support_email?: string | null; referral_code?: string };

export function BrandMark({ brand, size = "sm" }: { brand: BrandInfo; size?: "sm" | "lg" }) {
  const initials = brand.name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  const box = size === "lg" ? "h-14 w-14 text-xl" : "h-8 w-8 text-xs";
  return (
    <div className="flex items-center gap-3">
      {brand.logo_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={brand.logo_url} alt={brand.name} className={`${box} rounded-xl object-contain`} referrerPolicy="no-referrer" />
      ) : (
        <div className={`${box} flex shrink-0 items-center justify-center rounded-xl font-display font-bold text-void-950`}
          style={{ background: `linear-gradient(135deg, ${brand.primary_color}, ${brand.accent_color})` }}>{initials}</div>
      )}
      <div className="min-w-0">
        <div className={`truncate font-display font-semibold text-white ${size === "lg" ? "text-2xl" : "text-sm"}`}>{brand.name}</div>
        <div className="font-mono text-[10px] uppercase tracking-[0.18em]" style={{ color: brand.primary_color }}>propulsé par Sentinya</div>
      </div>
    </div>
  );
}
