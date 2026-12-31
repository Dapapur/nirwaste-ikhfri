"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Image from "next/image";
import {
  ChartBarIcon,
  PackageIcon,
  ShoppingCartIcon,
  SignOutIcon,
  SparkleIcon,
  SquaresFourIcon,
  TrashIcon,
  TrendUpIcon,
  XIcon,
} from "@phosphor-icons/react";
import { useWorkspace } from "@/features/workspace/provider";

export const navigationGroups = [
  {
    label: "Ruang kerja",
    links: [{ href: "/", label: "Ringkasan", icon: SquaresFourIcon }],
  },
  {
    label: "Operasional",
    links: [
      { href: "/inventory", label: "Persediaan", icon: PackageIcon },
      { href: "/demand", label: "Permintaan", icon: ChartBarIcon },
      { href: "/waste", label: "Limbah", icon: TrashIcon },
    ],
  },
  {
    label: "Analisis dan keputusan",
    links: [
      { href: "/forecast", label: "Prediksi & Risiko", icon: TrendUpIcon },
      { href: "/procurement", label: "Pengadaan", icon: ShoppingCartIcon },
      { href: "/agent", label: "Asisten AI", icon: SparkleIcon },
    ],
  },
] as const;

export function PrimaryNavigation({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const pathname = usePathname();
  const { session, canWrite, logout, busy } = useWorkspace();

  return (
    <>
      {open && (
        <button
          className="nav-scrim"
          tabIndex={-1}
          aria-label="Tutup navigasi"
          onClick={onClose}
        />
      )}
      <aside
        className={`sidebar ${open ? "open" : ""}`}
        id="primary-navigation"
        aria-label="Navigasi dan akun"
      >
        <Link className="sidebar-brand" href="/" onClick={onClose}>
          <Image
            src="/logo/nirwaste-lockup.svg"
            alt="NIRWASTE, ke ringkasan"
            width={124}
            height={19}
            loading="eager"
          />
        </Link>
        {open && (
          <button
            className="drawer-close"
            aria-label="Tutup navigasi"
            onClick={onClose}
          >
            <XIcon size={22} aria-hidden="true" />
          </button>
        )}
        <nav aria-label="Halaman">
          {navigationGroups.map((group) => (
            <div className="nav-group" key={group.label}>
              <p>{group.label}</p>
              {group.links.map(({ href, label, icon: Icon }) => {
                const current = pathname === href;
                return (
                  <Link
                    key={href}
                    className="nav-link"
                    aria-current={current ? "page" : undefined}
                    href={href}
                    onClick={onClose}
                  >
                    <Icon
                      size={18}
                      weight={current ? "fill" : "regular"}
                      aria-hidden="true"
                    />
                    {label}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="account">
          <div>
            <strong title={session?.actor.email}>{session?.actor.email}</strong>
            <span>{canWrite ? "Operator" : "Viewer, akses baca saja"}</span>
          </div>
          <button
            aria-label="Keluar"
            title="Keluar"
            onClick={() => void logout()}
            disabled={busy}
          >
            <SignOutIcon size={18} aria-hidden="true" />
          </button>
        </div>
      </aside>
    </>
  );
}
