import { DatabaseIcon } from "@phosphor-icons/react";
import { useState } from "react";
import type { Source } from "@/app/lib/api";
import { ActionSheet } from "@/components/shared/action-sheet";
import { DataTable } from "@/components/shared/data-table";
import { Empty, FormField } from "@/components/shared/forms";
import type { SharedPage } from "@/features/workspace/types";
import { acquiredAtUtc } from "@/lib/format";
import { provenanceLabel } from "@/lib/labels";

export function SourcesSection({
  base,
  canWrite,
  sources,
  busy,
  submit,
}: SharedPage) {
  const [sourceKind, setSourceKind] = useState<Source["kind"]>("synthetic");
  return (
    <>
      <section>
        <div className="section-head">
          <div>
            <h2>Sumber data</h2>
            <p>Setiap catatan operasional merujuk pada satu sumber.</p>
          </div>
          {canWrite && (
            <ActionSheet primary label="Daftarkan sumber" icon={DatabaseIcon}>
              {(done) => (
                <form
                  className="form-stack"
                  onSubmit={(event) =>
                    void submit(
                      event,
                      "source",
                      `${base}sources`,
                      "POST",
                      (data) => {
                        const kind = data.get("kind");
                        const common = {
                          kind,
                          origin: data.get("origin"),
                          version: data.get("version"),
                          license_status: data.get("license_status"),
                        };
                        if (kind === "synthetic") {
                          return {
                            ...common,
                            generator_run_id: data.get("generator_run_id"),
                          };
                        }
                        const observed = {
                          ...common,
                          acquired_at: acquiredAtUtc(data.get("acquired_at")),
                          content_hash: data.get("content_hash"),
                        };
                        return kind === "derived"
                          ? {
                              ...observed,
                              parent_source_ids: data
                                .getAll("parent_source_ids")
                                .map(String),
                              transformation_version: data.get(
                                "transformation_version",
                              ),
                            }
                          : observed;
                      },
                      "Sumber data tercatat.",
                      done,
                    )
                  }
                >
                  <FormField label="Jenis sumber">
                    <select
                      name="kind"
                      value={sourceKind}
                      onChange={(event) =>
                        setSourceKind(event.target.value as Source["kind"])
                      }
                    >
                      <option value="synthetic">Simulasi</option>
                      <option value="observed">Teramati</option>
                      <option value="derived">Turunan</option>
                    </select>
                  </FormField>
                  <FormField label="Asal">
                    <input
                      name="origin"
                      required
                      maxLength={500}
                      placeholder="Catatan operasional lokasi"
                    />
                  </FormField>
                  <FormField label="Versi">
                    <input
                      name="version"
                      required
                      maxLength={100}
                      defaultValue="1.0"
                    />
                  </FormField>
                  <FormField label="Status lisensi">
                    <input
                      name="license_status"
                      required
                      defaultValue="internal"
                    />
                  </FormField>
                  {sourceKind === "synthetic" ? (
                    <FormField label="ID run generator">
                      <input name="generator_run_id" maxLength={200} required />
                    </FormField>
                  ) : (
                    <>
                      <FormField label="Waktu perolehan (WIB)">
                        <input
                          name="acquired_at"
                          type="datetime-local"
                          step="60"
                          required
                        />
                        <small>Disimpan sebagai waktu UTC.</small>
                      </FormField>
                      <FormField label="SHA-256 berkas sumber">
                        <input
                          name="content_hash"
                          pattern="[0-9a-f]{64}"
                          maxLength={64}
                          required
                          placeholder="64 karakter heksadesimal"
                        />
                      </FormField>
                      {sourceKind === "derived" && (
                        <>
                          <FormField label="Sumber induk, satu atau lebih">
                            <select
                              name="parent_source_ids"
                              multiple
                              required
                              size={Math.min(Math.max(sources.length, 2), 5)}
                            >
                              {sources.map((source) => (
                                <option
                                  key={source.source_id}
                                  value={source.source_id}
                                >
                                  {provenanceLabel(source.kind)}:{" "}
                                  {source.origin}
                                </option>
                              ))}
                            </select>
                          </FormField>
                          <FormField label="Versi transformasi">
                            <input
                              name="transformation_version"
                              maxLength={100}
                              required
                              defaultValue="1.0"
                            />
                          </FormField>
                        </>
                      )}
                    </>
                  )}
                  <button className="button primary" disabled={busy}>
                    Daftarkan sumber
                  </button>
                </form>
              )}
            </ActionSheet>
          )}
        </div>
        {sources.length ? (
          <DataTable
            wide
            caption="Sumber data"
            headers={[
              "Asal",
              "Jenis",
              "Versi",
              "Lisensi",
              "Sumber induk",
              "ID",
            ]}
          >
            {sources.map((source) => (
              <tr key={source.source_id}>
                <th scope="row">
                  {source.origin || source.generator_run_id}
                  {source.generator_run_id && (
                    <small>{source.generator_run_id}</small>
                  )}
                </th>
                <td>{provenanceLabel(source.kind)}</td>
                <td>{source.version}</td>
                <td>{source.license_status.replaceAll("_", " ")}</td>
                <td>{source.parent_source_ids.length || "Tidak ada"}</td>
                <td>
                  <code title={source.source_id}>
                    {source.source_id.slice(0, 8)}
                  </code>
                </td>
              </tr>
            ))}
          </DataTable>
        ) : (
          <Empty>
            Belum ada sumber data. Daftarkan satu sebelum mencatat bahan.
          </Empty>
        )}
      </section>
    </>
  );
}
