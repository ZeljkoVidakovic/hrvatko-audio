import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { withBase } from "@/lib/base-path";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const disableCrawlers = process.env.NEXT_PUBLIC_DISABLE_CRAWLERS !== "0";

export const metadata: Metadata = {
  title: "Hrvatko MP3 Downloader",
  description: "Download YouTube music, YouTube videos, and videos from other websites.",
  robots: disableCrawlers ? { index: false, follow: false } : undefined,
  icons: {
    icon: [
      { url: withBase("/favicon.ico") },
      { url: withBase("/icon.svg"), type: "image/svg+xml" },
      { url: withBase("/icon.png"), type: "image/png" },
    ],
    apple: withBase("/apple-touch-icon.png"),
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  const personalUse = process.env.NEXT_PUBLIC_PERSONAL_USE_BANNER === "1";
  return (
    <html
      lang="en"
      className={`dark ${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-background text-foreground">
        {personalUse ? (
          <div className="border-b border-amber-500/40 bg-amber-950/70 px-4 py-2 text-center text-sm text-amber-50">
            Personal Use Only — This downloader is hosted strictly for personal use.
            <span className="mx-2 text-amber-200/70">/</span>
            Samo za osobnu upotrebu — Ovaj downloader je namijenjen isključivo za osobnu upotrebu.
          </div>
        ) : null}
        {children}
      </body>
    </html>
  );
}
