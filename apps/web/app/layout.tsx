import type { Metadata } from "next";
import localFont from "next/font/local";
import type { ReactNode } from "react";
import "./globals.css";

const manrope = localFont({
  src: "../public/type/Manrope.woff2",
  weight: "200 800",
  variable: "--font-manrope",
});
const fraunces = localFont({
  src: "../public/type/Fraunces.woff2",
  weight: "100 900",
  variable: "--font-fraunces",
  adjustFontFallback: "Times New Roman",
});

export const metadata: Metadata = {
  title: { default: "NIRWASTE", template: "%s · NIRWASTE" },
  description: "Perencanaan pengadaan dan pencegahan limbah pangan.",
  icons: { icon: "/logo/nirwaste-favicon.svg" },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="id" className={`${manrope.variable} ${fraunces.variable}`}>
      <body>{children}</body>
    </html>
  );
}
