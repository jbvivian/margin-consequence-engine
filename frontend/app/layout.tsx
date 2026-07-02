import type { Metadata } from "next";
import Link from "next/link";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Margin Consequence Engine",
  description:
    "Ledger-first margin consequence engine for a central Illinois corn/soybean rotation.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-slate-50 text-slate-900">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
            <Link href="/" className="font-semibold text-slate-900">
              Margin Consequence Engine
              <span className="ml-2 font-normal text-slate-400">central IL · corn/soybean</span>
            </Link>
          </div>
        </header>

        <div className="border-b border-amber-200 bg-amber-50">
          <p className="mx-auto max-w-5xl px-6 py-1.5 text-xs text-amber-800">
            Prototype — figures below may be seeded demo data, deterministic calculations, or
            manually entered. Each value carries its own confidence label; see the audit trail on
            each signal.
          </p>
        </div>

        <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">{children}</main>

        <footer className="border-t border-slate-200 bg-white py-4">
          <p className="mx-auto max-w-5xl px-6 text-xs text-slate-400">
            Deterministic before it is articulate — margin math runs in the backend engine, never
            in this browser.
          </p>
        </footer>
      </body>
    </html>
  );
}
