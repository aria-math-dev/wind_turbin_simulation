import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./globals.css";

export const metadata: Metadata = {
  title: "Galeform — Structural Wind & Coastal Surge Workbench",
  description: "Parametric 3D wind pressure, boundary-layer flow, and coastal storm-surge screening.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
