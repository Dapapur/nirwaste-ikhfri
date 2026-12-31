"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Overview } from "@/features/overview/overview";
import { useWorkspace } from "@/features/workspace/provider";

export function OverviewRoute() {
  const {
    selectedLocation,
    session,
    items,
    from,
    to,
    canWrite,
    pageLoading,
    pageError,
    setSelectedItem,
  } = useWorkspace();
  if (!selectedLocation || !session || !from || !to) return null;
  // Until reference data arrives, an empty list does not mean "no ingredients".
  if (!items.length && pageLoading)
    return (
      <p className="band muted" role="status">
        Memuat kondisi lokasi…
      </p>
    );
  // The shell already shows why. Without ingredients there is nothing to judge.
  if (!items.length && pageError)
    return (
      <>
        <PageHeader title="Ringkasan" />
        <p className="band muted">Kondisi lokasi tidak tersedia.</p>
      </>
    );
  return (
    <Overview
      key={`${session.actor.id}:${selectedLocation}`}
      locationId={selectedLocation}
      items={items}
      canWrite={canWrite}
      initialFrom={from}
      initialTo={to}
      onSelectItem={setSelectedItem}
    />
  );
}
