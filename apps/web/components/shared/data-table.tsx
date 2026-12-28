import type { ReactNode } from "react";

type Header = string | { label: string; numeric: true };

/** Use `wide` when the columns need horizontal scrolling on small screens. */
export function DataTable({
  caption,
  headers,
  wide = false,
  children,
}: {
  caption: string;
  headers: Header[];
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      className={`table-wrap ${wide ? "wide" : ""}`}
      role="region"
      aria-label={caption}
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            {headers.map((header) => {
              const label = typeof header === "string" ? header : header.label;
              return (
                <th
                  key={label}
                  scope="col"
                  className={typeof header === "string" ? undefined : "num"}
                >
                  {label}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export const num = (label: string) => ({ label, numeric: true }) as const;
