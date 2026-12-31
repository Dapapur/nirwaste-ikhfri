import type { ReactNode } from "react";

type Header =
  string | { label: string; numeric?: boolean; content?: ReactNode };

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
              const column =
                typeof header === "string" ? { label: header } : header;
              return (
                <th
                  key={column.label}
                  scope="col"
                  className={column.numeric ? "num" : undefined}
                >
                  {column.content ?? column.label}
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
