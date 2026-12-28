"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Image from "next/image";
import {
  ChartBarIcon,
  ChartLineUpIcon,
  ChatCenteredTextIcon,
  PackageIcon,
  ShoppingCartIcon,
  SignOutIcon,
  SquaresFourIcon,
  TrashIcon,
  XIcon,
} from "@phosphor-icons/react";
import { useWorkspace } from "@/features/workspace/provider";

const groups = [
  {
    label: "Catatan operasional",
    links: [
      { href: "/", label: "Ringkasan", icon: SquaresFourIcon },
      { href: "/inventory", label: "Persediaan", icon: PackageIcon },
      { href: "/demand", label: "Permintaan", icon: ChartBarIcon },
      { href: "/waste", label: "Limbah", icon: TrashIcon },
    ],
  },
  {
    label: "Perencanaan",
    links: [
      { href: "/forecast", label: "Prediksi & Risiko", icon: ChartLineUpIcon },
      { href: "/procurement", label: "Pengadaan", icon: ShoppingCartIcon },
      { href: "/agent", label: "Asisten AI", icon: ChatCenteredTextIcon },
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
  const {
    session,
    selectedLocation,
    setSelectedLocation,
    canWrite,
    logout,
    busy,
  } = useWorkspace();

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
            src="/logo/nirwaste-lockup-white.svg"
            alt="NIRWASTE, ke ringkasan"
            width={152}
            height={23}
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
        <label className="location-field">
          Lokasi aktif
          <select
            value={selectedLocation}
            title={selectedLocation}
            onChange={(event) => setSelectedLocation(event.target.value)}
          >
            {session?.memberships.map((membership) => (
              <option
                key={membership.location_id}
                value={membership.location_id}
              >
                Lokasi {membership.location_id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
        <nav aria-label="Halaman">
          {groups.map((group) => (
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
                      size={20}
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
          <strong title={session?.actor.email}>{session?.actor.email}</strong>
          <span>{canWrite ? "Operator" : "Viewer, akses baca saja"}</span>
          <button onClick={() => void logout()} disabled={busy}>
            <SignOutIcon size={18} aria-hidden="true" />
            Keluar
          </button>
        </div>
      </aside>
    </>
  );
}
