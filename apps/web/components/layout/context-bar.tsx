import { MapPinIcon } from "@phosphor-icons/react";
import { useWorkspace } from "@/features/workspace/provider";
import { formatDate } from "@/lib/format";

/** Active location and business date, above every page. */
export function ContextBar() {
  const {
    session,
    selectedLocation,
    setSelectedLocation,
    pageLoading,
    todayDate,
  } = useWorkspace();
  return (
    <div className="context-bar">
      <div>
        <label>
          <span className="sr-only">Lokasi aktif</span>
          <MapPinIcon size={18} aria-hidden="true" />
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
      </div>
      <p role="status">
        {pageLoading
          ? "Memuat data…"
          : todayDate && (
              <>
                <span className="long">{formatDate(todayDate, "full")}</span>
                <span className="short">{formatDate(todayDate)}</span>
              </>
            )}
      </p>
    </div>
  );
}
