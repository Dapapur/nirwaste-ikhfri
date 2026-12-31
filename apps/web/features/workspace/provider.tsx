"use client";

import { createContext, useContext, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  ApiError,
  request,
  type Batch,
  type DemandRecord,
  type Inbound,
  type Item,
  type Page,
  type Session,
  type Source,
  type Supplier,
  type SupplierTerm,
} from "@/app/lib/api";
import { endpoint } from "@/lib/format";
import type {
  Metrics,
  WorkspaceContextValue,
} from "@/features/workspace/types";

const today = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(
    new Date(),
  );
const dateAgo = (days: number) => {
  const date = new Date(`${today()}T00:00:00+07:00`);
  date.setUTCDate(date.getUTCDate() - days);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(
    date,
  );
};
const id = () => crypto.randomUUID();
type SourcePage = Page<Source>;
type ItemPage = Page<Item>;
type SupplierPage = Page<Supplier>;
type BatchPage = Page<Batch>;
type DemandPage = Page<DemandRecord>;
type InboundPage = Page<Inbound>;
function requestFingerprint(body: unknown): string {
  if (body instanceof FormData) {
    return JSON.stringify(
      Array.from(body.entries(), ([key, value]) => [
        key,
        value instanceof File
          ? [value.name, value.size, value.lastModified]
          : value,
      ]),
    );
  }
  if (typeof body === "object" && body !== null && !Array.isArray(body)) {
    const stable = { ...body } as Record<string, unknown>;
    delete stable.event_id;
    delete stable.occurred_at;
    return JSON.stringify(stable);
  }
  return JSON.stringify(body);
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [session, setSession] = useState<Session | null>(null);
  const [loadingSession, setLoadingSession] = useState(true);
  const [loginError, setLoginError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedLocation, setSelectedLocation] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [terms, setTerms] = useState<SupplierTerm[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [inbounds, setInbounds] = useState<Inbound[]>([]);
  const [demand, setDemand] = useState<DemandRecord[]>([]);
  const [metrics, setMetrics] = useState<Metrics["metrics"]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [selectedItem, setSelectedItem] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [pageError, setPageError] = useState("");
  const [pageLoading, setPageLoading] = useState(false);
  const [todayDate, setTodayDate] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const requestKeys = useRef(
    new Map<string, { fingerprint: string; key: string; body: unknown }>(),
  );
  const currentRole =
    session?.memberships.find(
      (membership) => membership.location_id === selectedLocation,
    )?.role ?? "viewer";
  const canWrite = currentRole === "operator";

  useEffect(() => {
    queueMicrotask(() => {
      const current = today();
      setTodayDate(current);
      setFrom(dateAgo(30));
      setTo(current);
    });
  }, []);

  const getError = (error: unknown) =>
    error instanceof Error ? error.message : "Permintaan belum berhasil.";
  const loadSession = useCallback(async () => {
    try {
      const current = await request<Session>("/api/session");
      setSession(current);
      setSelectedLocation((previous) =>
        current.memberships.some(
          (membership) => membership.location_id === previous,
        )
          ? previous
          : (current.memberships[0]?.location_id ?? ""),
      );
      setLoginError("");
    } catch (error) {
      setSession(null);
      if (error instanceof ApiError && error.status !== 401)
        setLoginError(error.message);
    } finally {
      setLoadingSession(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadSession();
    });
  }, [loadSession]);

  const send = useCallback(
    async <T,>(
      path: string,
      method: string,
      body: unknown,
      formId: string,
    ): Promise<T> => {
      if (!session) throw new Error("Sesi tidak tersedia.");
      const fingerprint = requestFingerprint(body);
      const prior = requestKeys.current.get(formId);
      const key = prior?.fingerprint === fingerprint ? prior.key : id();
      const exactBody = prior?.fingerprint === fingerprint ? prior.body : body;
      requestKeys.current.set(formId, { fingerprint, key, body: exactBody });
      const isForm = exactBody instanceof FormData;
      try {
        const result = await request<T>(path, {
          method,
          headers: {
            "X-CSRF-Token": session.csrf_token,
            "Idempotency-Key": key,
            ...(isForm ? {} : { "Content-Type": "application/json" }),
          },
          body: isForm ? exactBody : JSON.stringify(exactBody),
        });
        requestKeys.current.delete(formId);
        return result;
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          setSession(null);
          setLoginError("Sesi berakhir. Silakan masuk kembali.");
        }
        throw error;
      }
    },
    [session],
  );

  // Only the newest load may apply its result. Without this, changing the
  // ingredient during a reload lets two loads undo each other's selection.
  const loadVersion = useRef(0);
  const latestLoad = useRef<() => Promise<void>>(async () => {});
  const loadData = useCallback(async () => {
    if (!session || !selectedLocation || !todayDate || !from || !to) return;
    const version = ++loadVersion.current;
    const stale = () => version !== loadVersion.current;
    setPageLoading(true);
    setPageError("");
    const base = endpoint(selectedLocation, "");
    try {
      const [sourcePage, itemPage, supplierPage] = await Promise.all([
        request<SourcePage>(`${base}sources?limit=100`),
        request<ItemPage>(`${base}items?limit=100`),
        request<SupplierPage>(`${base}suppliers?limit=100`),
      ]);
      if (stale()) return;
      setSources(sourcePage.items);
      setItems(itemPage.items);
      setSuppliers(supplierPage.items);
      const chosenItem = itemPage.items.some(
        (item) => item.item_id === selectedItem,
      )
        ? selectedItem
        : (itemPage.items[0]?.item_id ?? "");
      setSelectedItem(chosenItem);
      const fetchedTerms = chosenItem
        ? await request<{ items: SupplierTerm[] }>(
            `${base}supplier-terms?item_id=${chosenItem}`,
          )
        : { items: [] };
      if (stale()) return;
      setTerms(fetchedTerms.items);
      if (chosenItem && ["/inventory", "/waste"].includes(pathname)) {
        const batchPage = await request<BatchPage>(
          `${base}inventory/batches?item_id=${chosenItem}&limit=100`,
        );
        if (stale()) return;
        setBatches(batchPage.items);
        const inboundPage = await request<InboundPage>(
          `${base}inbound?item_id=${chosenItem}&limit=100`,
        );
        if (stale()) return;
        setInbounds(inboundPage.items);
      } else {
        setBatches([]);
        setInbounds([]);
      }
      if (chosenItem && pathname === "/demand") {
        const query = new URLSearchParams({
          item_id: chosenItem,
          from,
          to,
          limit: "50",
        });
        const demandPage = await request<DemandPage>(`${base}demand?${query}`);
        if (stale()) return;
        setDemand(demandPage.items);
        setNextCursor(demandPage.next_cursor);
      } else {
        setDemand([]);
        setNextCursor(null);
      }
      if (itemPage.items.length && pathname === "/waste") {
        const query = new URLSearchParams({
          from: todayDate,
          to: todayDate,
        });
        if (chosenItem) query.append("item_ids", chosenItem);
        const result = await request<Metrics>(`${base}metrics?${query}`);
        if (stale()) return;
        setMetrics(result.metrics);
      } else setMetrics([]);
    } catch (error) {
      if (stale()) return;
      if (error instanceof ApiError && error.status === 401) {
        setSession(null);
        setLoginError("Sesi berakhir. Silakan masuk kembali.");
      } else setPageError(getError(error));
    } finally {
      if (!stale()) setPageLoading(false);
    }
  }, [session, selectedLocation, pathname, from, to, selectedItem, todayDate]);

  useEffect(() => {
    latestLoad.current = loadData;
    queueMicrotask(() => {
      void loadData();
    });
  }, [loadData]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setLoginError("");
    const data = new FormData(event.currentTarget);
    try {
      await request("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: data.get("email"),
          password: data.get("password"),
        }),
      });
      await loadSession();
      router.replace("/");
    } catch (error) {
      setLoginError(
        error instanceof ApiError && error.status === 401
          ? "Email atau kata sandi tidak valid."
          : getError(error),
      );
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    if (!session) return;
    setBusy(true);
    try {
      await request("/api/session", {
        method: "DELETE",
        headers: { "X-CSRF-Token": session.csrf_token },
      });
      setSession(null);
      router.replace("/");
    } catch (error) {
      setPageError(getError(error));
    } finally {
      setBusy(false);
    }
  }

  async function submit(
    event: FormEvent<HTMLFormElement>,
    key: string,
    path: string,
    method: string,
    build: (data: FormData) => unknown,
    success: string,
    after?: () => Promise<unknown>,
  ) {
    event.preventDefault();
    if (!canWrite || busy) return;
    const form = event.currentTarget;
    setBusy(true);
    setPageError("");
    setStatusMessage("");
    try {
      await send(path, method, build(new FormData(event.currentTarget)), key);
      setStatusMessage(success);
      form.reset();
      await after?.();
      await latestLoad.current();
    } catch (error) {
      setPageError(getError(error));
    } finally {
      setBusy(false);
    }
  }

  async function importFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canWrite || busy || !selectedLocation) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const file = data.get("file");
    if (!(file instanceof File) || !file.size) {
      setPageError("Pilih berkas CSV terlebih dahulu.");
      return;
    }
    if (file.size > 1_000_000) {
      setPageError("Ukuran berkas maksimum 1 MB.");
      return;
    }
    data.delete("file");
    data.delete("source_id");
    data.append(
      "source_id",
      String(
        form.elements.namedItem("source_id") instanceof HTMLSelectElement
          ? (form.elements.namedItem("source_id") as HTMLSelectElement).value
          : "",
      ),
    );
    data.append("file", file);
    setBusy(true);
    setPageError("");
    setStatusMessage("");
    try {
      const result = await send<{
        record_count: number;
        inserted_count: number;
        duplicate_count: number;
      }>(
        endpoint(selectedLocation, "imports/demand"),
        "POST",
        data,
        "demand-import",
      );
      setStatusMessage(
        `Impor diterima: ${result.inserted_count} catatan baru, ${result.duplicate_count} duplikat.`,
      );
      form.reset();
      await latestLoad.current();
    } catch (error) {
      setPageError(getError(error));
    } finally {
      setBusy(false);
    }
  }

  const base = selectedLocation ? endpoint(selectedLocation, "") : "";
  const refresh = async () => latestLoad.current();
  const value: WorkspaceContextValue = {
    pathname,
    session,
    loadingSession,
    loginError,
    busy,
    selectedLocation,
    sources,
    items,
    suppliers,
    terms,
    batches,
    inbounds,
    demand,
    metrics,
    nextCursor,
    selectedItem,
    statusMessage,
    pageError,
    pageLoading,
    todayDate,
    from,
    to,
    currentRole,
    canWrite,
    base,
    setSelectedLocation,
    setSelectedItem,
    setPageError,
    setStatusMessage,
    setFrom,
    setTo,
    setNextCursor,
    setDemand,
    loadData,
    refresh,
    submit,
    send,
    importFile,
    login,
    logout,
  };
  return (
    <WorkspaceContext.Provider value={value}>
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value)
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  return value;
}
