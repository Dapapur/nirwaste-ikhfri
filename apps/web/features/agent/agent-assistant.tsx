"use client";

import Link from "next/link";
import {
  ChartBarIcon,
  ClipboardTextIcon,
  HourglassMediumIcon,
  PackageIcon,
  ShoppingCartIcon,
  SparkleIcon,
  TrendUpIcon,
  type Icon,
} from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ApiError, request, type Item } from "@/app/lib/api";
import { PageHeader } from "@/components/layout/page-header";
import {
  Empty,
  ErrorNotice,
  FormField,
  Segmented,
} from "@/components/shared/forms";
import {
  isAgentResponse,
  isPositiveDecimal,
  parseStoredAgentRequest,
  type AgentRequestBody,
  type AgentResponse,
  type StoredAgentRequest,
} from "@/features/agent/agent-protocol";
import { AgentResult } from "@/features/agent/agent-result";
import { toolLabels } from "@/features/agent/agent-labels";
import { ConstraintTable } from "@/features/procurement/constraint-table";
import { endpoint } from "@/lib/format";

const prompts = {
  analysis: [
    "Bahan mana yang berisiko terbuang?",
    "Periksa stok layak pakai dan batas pakainya.",
  ],
  proposal: ["Susun rekomendasi pengadaan tujuh hari."],
} as const;

/** The wire message prefixes validated limits; people only see what they wrote. */
const ownWords = (message: string) =>
  message.split("\n\nUser request: ").pop() ?? message;

const toolIcons: Record<string, Icon> = {
  get_inventory: PackageIcon,
  forecast_demand: TrendUpIcon,
  analyze_waste_risk: HourglassMediumIcon,
  recommend_procurement: ShoppingCartIcon,
  get_metrics: ChartBarIcon,
  create_proposal: ClipboardTextIcon,
};

export function AgentAssistant({
  actorId,
  locationId,
  csrfToken,
  canWrite,
  items,
  operationalDate,
}: {
  actorId: string;
  locationId: string;
  csrfToken: string;
  canWrite: boolean;
  items: Item[];
  operationalDate: string;
}) {
  const [mode, setMode] = useState<"analysis" | "proposal">("analysis");
  const [message, setMessage] = useState("");
  const [asOf, setAsOf] = useState(operationalDate);
  const [horizon, setHorizon] = useState("7");
  const [budget, setBudget] = useState("");
  const [priority, setPriority] = useState<Record<string, string>>({});
  const [bounds, setBounds] = useState<Record<string, string>>({});
  const [result, setResult] = useState<AgentResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState("");
  const [durationMs, setDurationMs] = useState<number | null>(null);
  const [recoveryRequest, setRecoveryRequest] =
    useState<StoredAgentRequest | null>(null);
  const busyRef = useRef(false);
  const mounted = useRef(true);
  const requestController = useRef<AbortController | null>(null);
  const base = endpoint(locationId, "agent/runs");
  const storageKey = `nirwaste-agent-idempotency:${actorId}:${locationId}`;

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      requestController.current?.abort();
    };
  }, []);

  useEffect(() => {
    const task = window.setTimeout(() => {
      try {
        const stored = sessionStorage.getItem(storageKey);
        if (!stored) return;
        const saved = parseStoredAgentRequest(
          JSON.parse(stored) as unknown,
          actorId,
          locationId,
        );
        if (saved) setRecoveryRequest(saved);
        else sessionStorage.removeItem(storageKey);
      } catch {
        setError(
          "Permintaan tersimpan tidak dapat dibaca dari sesi browser ini.",
        );
      }
    }, 0);
    return () => window.clearTimeout(task);
  }, [actorId, locationId, storageKey]);

  const orderedItems = useMemo(
    () =>
      Object.entries(priority)
        .filter(([, rank]) => rank !== "")
        .sort((a, b) => Number(a[1]) - Number(b[1]))
        .map(([itemId]) => itemId),
    [priority],
  );
  const validPriority =
    orderedItems.length === items.length &&
    new Set(Object.values(priority).filter(Boolean)).size === items.length;
  const validBounds =
    items.length > 0 &&
    items.every((item) => isPositiveDecimal(bounds[item.item_id] ?? ""));
  const validBudget = /^\d{1,15}$/.test(budget);
  const validHorizon =
    Number.isInteger(Number(horizon)) &&
    Number(horizon) >= 1 &&
    Number(horizon) <= 30;

  async function sendAgentRequest(saved: StoredAgentRequest) {
    if (busyRef.current || !canWrite) return;
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(saved));
    } catch {
      setError(
        "Browser tidak dapat menyimpan kunci permintaan untuk pemulihan aman.",
      );
      return;
    }
    setRecoveryRequest(saved);
    const controller = new AbortController();
    requestController.current = controller;
    busyRef.current = true;
    setBusy(true);
    setError("");
    setResult(null);
    setSent(ownWords(saved.body.message));
    setDurationMs(null);
    const started = performance.now();
    try {
      const response = await request<unknown>(base, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
          "Idempotency-Key": saved.key,
        },
        body: JSON.stringify(saved.body),
        signal: controller.signal,
      });
      if (!isAgentResponse(response))
        throw new Error("Respons asisten tidak lengkap atau tidak valid.");
      if (!mounted.current) return;
      sessionStorage.removeItem(storageKey);
      setRecoveryRequest(null);
      setResult(response);
      setDurationMs(Math.round(performance.now() - started));
    } catch (cause) {
      if (
        !mounted.current ||
        (cause instanceof DOMException && cause.name === "AbortError")
      )
        return;
      const definitiveRejection =
        cause instanceof ApiError && cause.status < 500 && cause.status !== 409;
      if (definitiveRejection) {
        sessionStorage.removeItem(storageKey);
        setRecoveryRequest(null);
      } else setRecoveryRequest(saved);
      setError(
        cause instanceof ApiError && cause.status === 401
          ? "Sesi berakhir. Masuk kembali sebelum menjalankan asisten."
          : cause instanceof ApiError && cause.status === 403
            ? "Akses asisten hanya tersedia bagi operator lokasi."
            : cause instanceof ApiError
              ? cause.message
              : "Bukti hasil belum diterima. Kirim ulang permintaan yang sama untuk memeriksa hasilnya.",
      );
    } finally {
      busyRef.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busyRef.current || !canWrite || !message.trim()) return;
    if (
      mode === "proposal" &&
      (!validPriority || !validBounds || !validBudget || !validHorizon || !asOf)
    ) {
      setError(
        "Lengkapi tanggal, rentang, anggaran, urutan semua bahan, dan pembelian maksimum tiap bahan.",
      );
      return;
    }

    const priorityOrder = orderedItems;
    const body: AgentRequestBody =
      mode === "proposal"
        ? {
            message: `Prepare a procurement recommendation and create a procurement proposal for ${horizon} days on operational date ${asOf}. Budget IDR ${budget}. Priority ${priorityOrder.join(", ")}.\n\nUser request: ${message.trim()}`,
            order_bounds: Object.fromEntries(
              items.map((item) => [item.item_id, bounds[item.item_id]]),
            ),
          }
        : { message: message.trim() };
    const saved = recoveryRequest;
    if (saved) {
      if (JSON.stringify(saved.body) !== JSON.stringify(body)) {
        setError(
          "Periksa hasil permintaan sebelumnya sebelum mengirim isi yang berbeda.",
        );
        return;
      }
      await sendAgentRequest(saved);
      return;
    }
    await sendAgentRequest({
      actorId,
      locationId,
      body,
      key: crypto.randomUUID(),
    });
  }

  async function recoverPreviousRequest() {
    if (recoveryRequest) await sendAgentRequest(recoveryRequest);
  }

  if (!canWrite)
    return (
      <>
        <PageHeader title="Asisten AI" />
        <section className="band">
          <Empty>
            Asisten hanya dapat dijalankan oleh operator lokasi. Anda tetap
            dapat membaca{" "}
            <Link className="text-link" href="/forecast">
              prediksi dan risiko
            </Link>{" "}
            serta{" "}
            <Link className="text-link" href="/procurement">
              proposal pengadaan
            </Link>
            .
          </Empty>
        </section>
      </>
    );

  const locked = busy || recoveryRequest !== null;
  return (
    <>
      <PageHeader title="Asisten AI">
        <p className="muted">
          Asisten memeriksa data lokasi. Keputusan tetap di tangan Anda.
        </p>
      </PageHeader>
      <section className="band" aria-label="Permintaan">
        <form className="command" onSubmit={(event) => void submit(event)}>
          <Segmented
            legend="Tujuan"
            name="agent-mode"
            value={mode}
            onChange={setMode}
            disabled={locked}
            options={[
              ["analysis", "Analisis saja"],
              ["proposal", "Siapkan proposal"],
            ]}
          />

          <div className="command-box">
            <textarea
              aria-label="Permintaan"
              placeholder="Tulis yang perlu diperiksa"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              maxLength={3500}
              rows={3}
              required
              disabled={locked}
            />
            <div className="command-foot">
              <div className="prompts">
                {!message &&
                  !locked &&
                  prompts[mode].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      className="link-button"
                      onClick={() => setMessage(prompt)}
                    >
                      {prompt}
                    </button>
                  ))}
              </div>
              {!(recoveryRequest && !busy) && (
                <button
                  className="button primary"
                  disabled={
                    busy ||
                    !message.trim() ||
                    (mode === "proposal" &&
                      (!validPriority ||
                        !validBounds ||
                        !validBudget ||
                        !validHorizon))
                  }
                >
                  {busy
                    ? "Memeriksa…"
                    : mode === "proposal"
                      ? "Siapkan proposal"
                      : "Jalankan analisis"}
                </button>
              )}
            </div>
          </div>
          {mode === "proposal" && (
            <fieldset className="fieldset limits" disabled={locked}>
              <legend>Batas dari operator</legend>
              <div className="form-stack">
                <div className="field-pair">
                  <FormField label="Tanggal operasional">
                    <input
                      type="date"
                      value={asOf}
                      required
                      onChange={(event) => setAsOf(event.target.value)}
                    />
                  </FormField>
                  <FormField label="Rentang (1 sampai 30 hari)">
                    <input
                      type="number"
                      min="1"
                      max="30"
                      value={horizon}
                      required
                      onChange={(event) => setHorizon(event.target.value)}
                    />
                  </FormField>
                </div>
                <FormField label="Anggaran maksimum (IDR)">
                  <input
                    type="number"
                    min="0"
                    step="1"
                    value={budget}
                    required
                    onChange={(event) => setBudget(event.target.value)}
                  />
                </FormField>
              </div>
              <ConstraintTable
                {...{ items, priority, setPriority, bounds, setBounds }}
              />
            </fieldset>
          )}
          <ErrorNotice error={error} />
          {recoveryRequest && !busy && (
            <div className="form-stack" role="status">
              <p>
                Hasil permintaan sebelumnya belum diterima. Memeriksanya tidak
                membuat proposal kedua.
              </p>
              <button
                className="button primary"
                type="button"
                onClick={() => void recoverPreviousRequest()}
              >
                Periksa permintaan sebelumnya
              </button>
            </div>
          )}
        </form>
      </section>
      <section className="band" aria-label="Hasil" aria-busy={busy}>
        {sent && (
          <p className="asked">
            <strong>Permintaan Anda</strong>
            {sent}
          </p>
        )}
        <div aria-live="polite">
          {busy ? (
            <p role="status">
              Asisten sedang memeriksa data lokasi. Langkahnya tampil setelah
              hasil terverifikasi diterima.
            </p>
          ) : result ? (
            <AgentResult
              result={result}
              items={items}
              durationMs={durationMs}
            />
          ) : (
            !sent && (
              <>
                <h2>Yang dapat diperiksa asisten</h2>
                <ul className="tool-index">
                  {Object.entries(toolLabels).map(([tool, [label, detail]]) => {
                    const ToolIcon = toolIcons[tool] ?? SparkleIcon;
                    return (
                      <li key={tool}>
                        <ToolIcon size={22} aria-hidden="true" />
                        <span>
                          {label}
                          <small>{detail}</small>
                        </span>
                      </li>
                    );
                  })}
                </ul>
                <p className="muted small">
                  Asisten tidak dapat menyetujui proposal, mengirim pesanan,
                  atau membayar.
                </p>
              </>
            )
          )}
        </div>
      </section>
    </>
  );
}
