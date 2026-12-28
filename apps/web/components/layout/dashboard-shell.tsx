"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Image from "next/image";
import { ListIcon } from "@phosphor-icons/react";
import { useWorkspace } from "@/features/workspace/provider";
import { formatDate } from "@/lib/format";
import { LoginScreen } from "./login-screen";
import { PrimaryNavigation } from "@/components/layout/primary-navigation";
import { Empty, ErrorNotice, SuccessNotice } from "@/components/shared/forms";

const pageTitle: Record<string, string> = {
  "/": "Ringkasan",
  "/inventory": "Persediaan",
  "/demand": "Permintaan",
  "/waste": "Limbah",
  "/forecast": "Prediksi & Risiko",
  "/procurement": "Pengadaan",
  "/agent": "Asisten AI",
};

export function DashboardShell({ children }: { children: ReactNode }) {
  const {
    pathname,
    session,
    loadingSession,
    selectedLocation,
    statusMessage,
    pageError,
    pageLoading,
    todayDate,
  } = useWorkspace();
  const [mobileNav, setMobileNav] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!mobileNav) return;
    const wide = window.matchMedia("(min-width: 961px)");
    const closeOnResize = () => {
      if (wide.matches) setMobileNav(false);
    };
    wide.addEventListener("change", closeOnResize);
    document
      .querySelector<HTMLElement>(".sidebar.open [aria-current='page']")
      ?.focus();
    const returnTarget = trigger.current;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNav(false);
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      wide.removeEventListener("change", closeOnResize);
      document.removeEventListener("keydown", closeOnEscape);
      if (!wide.matches) returnTarget?.focus();
    };
  }, [mobileNav]);

  if (loadingSession)
    return (
      <main className="session-check" aria-busy="true">
        <Image
          src="/logo/nirwaste-mark.svg"
          alt=""
          width={52}
          height={52}
          loading="eager"
        />
        <h1>NIRWASTE</h1>
        <p className="muted small" role="status">
          Memeriksa sesi…
        </p>
      </main>
    );

  if (!session) return <LoginScreen />;

  return (
    <>
      <a className="skip-link" href="#main-content">
        Lewati ke konten
      </a>
      <PrimaryNavigation open={mobileNav} onClose={() => setMobileNav(false)} />
      <div className="main-frame" inert={mobileNav}>
        <header className="mobile-bar">
          <Image
            src="/logo/nirwaste-lockup-white.svg"
            alt="NIRWASTE"
            width={124}
            height={19}
          />
          <button
            ref={trigger}
            aria-controls="primary-navigation"
            aria-expanded={mobileNav}
            onClick={() => setMobileNav(true)}
          >
            <ListIcon size={22} aria-hidden="true" />
            Menu
          </button>
        </header>
        <main id="main-content" className="content" tabIndex={-1}>
          <div className="page-head">
            <h1>{pageTitle[pathname] ?? "Ringkasan"}</h1>
            <p role="status">
              {pageLoading
                ? "Memuat data tersimpan…"
                : todayDate && formatDate(todayDate, "full")}
            </p>
          </div>
          <div className="notice-dock">
            <ErrorNotice error={pageError} />
            <SuccessNotice value={statusMessage} />
          </div>
          {!pageLoading && !selectedLocation ? (
            <Empty>
              Akun ini belum memiliki lokasi. Hubungi administrator untuk
              mendapatkan akses.
            </Empty>
          ) : (
            children
          )}
        </main>
      </div>
    </>
  );
}
