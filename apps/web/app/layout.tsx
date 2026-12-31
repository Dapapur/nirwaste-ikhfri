import type { Metadata } from "next";
import localFont from "next/font/local";
import type { ReactNode } from "react";
import "./globals.css";

const switzer = localFont({
  src: "../public/type/Switzer-Variable.woff2",
  weight: "100 900",
  variable: "--font-switzer",
});

export const metadata: Metadata = {
  title: { default: "NIRWASTE", template: "%s · NIRWASTE" },
  description: "Perencanaan pengadaan dan pencegahan limbah pangan.",
  icons: { icon: "/logo/nirwaste-favicon.svg" },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="id" className={switzer.variable}>
      <body>{children}</body>
    </html>
  );
}
