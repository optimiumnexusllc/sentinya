import type { Metadata, Viewport } from "next";

export const metadata: Metadata = {
  title: "Sentinya terrain",
  manifest: "/manifest-terrain.webmanifest",
  appleWebApp: { capable: true, title: "Sentinya", statusBarStyle: "black-translucent" },
  icons: { apple: "/icons/terrain-192.png" },
};

export const viewport: Viewport = {
  themeColor: "#03050a",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function TerrainLayout({ children }: { children: React.ReactNode }) {
  return children;
}
