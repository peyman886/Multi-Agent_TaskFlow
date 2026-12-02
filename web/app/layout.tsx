import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Vazirmatn } from "next/font/google";
import { Shell } from "@/components/Shell";
import { exportedAt, meta } from "@/lib/data";
import { stamp } from "@/lib/format";
import "./globals.css";

const plex = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono" });
const vazir = Vazirmatn({ subsets: ["arabic", "latin"], weight: ["400", "500", "600"], variable: "--font-vazir" });

export const metadata: Metadata = {
  title: { default: "PR Crew", template: "%s · PR Crew" },
  description: "A LangGraph multi-agent team that turns issues into tested pull requests.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${plex.variable} ${plexMono.variable} ${vazir.variable}`}>
      <body>
        <Shell repo={meta().repo} exported={stamp(exportedAt())}>
          {children}
        </Shell>
      </body>
    </html>
  );
}
