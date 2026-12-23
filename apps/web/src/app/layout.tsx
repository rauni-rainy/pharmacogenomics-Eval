import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Prakriti · Pharmacogenomics evidence explorer",
  description: "Inspect synthetic observations and compare published population frequencies.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>
    <header className="mast wrap">
      <Link href="/" className="wordmark"><span aria-hidden="true">✳</span> Prakriti</Link>
      <nav><Link href="/panel">Panel review</Link><Link href="/report/complete">Report</Link><Link href="/upload">Samples</Link></nav>
    </header>
    {children}
    <footer className="wrap">Educational use only · No medication safety or ancestry assessment</footer>
  </body></html>;
}
