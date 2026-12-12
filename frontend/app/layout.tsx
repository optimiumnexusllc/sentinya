import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sentinya — the early-warning intelligence for life",
  description: "Plateforme agentique de bioinformatique : surveillance, sélection génétique, données.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
