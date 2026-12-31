import { serverMessage } from "@/lib/server-messages";

export type ApiErrorBody = {
  error?: { code?: string; message?: string; details?: unknown };
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
    readonly details?: unknown,
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
  }).catch((error: unknown) => {
    if (init.signal?.aborted) throw error;
    // Stays a plain Error: callers treat a missing response as uncertain delivery.
    throw new Error("Tidak dapat terhubung ke server. Periksa koneksi Anda.", {
      cause: error,
    });
  });
  if (response.status === 204) return undefined as T;
  const value: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = value as ApiErrorBody;
    throw new ApiError(
      error.error?.message
        ? serverMessage(error.error.message)
        : messageForStatus(response.status),
      response.status,
      error.error?.code,
      error.error?.details,
    );
  }
  return value as T;
}

export function messageForStatus(status: number): string {
  switch (status) {
    case 401:
      return "Sesi berakhir. Silakan masuk kembali.";
    case 403:
      return "Akses tidak diizinkan untuk tindakan ini.";
    case 404:
      return "Data tidak ditemukan atau tidak tersedia di lokasi ini.";
    case 409:
      return "Data berubah atau permintaan sudah diproses. Muat ulang sebelum mencoba lagi.";
    case 413:
      return "Ukuran berkas melewati batas yang diizinkan.";
    case 422:
      return "Periksa kembali data yang dimasukkan.";
    case 429:
      return "Terlalu banyak permintaan. Tunggu sebelum mencoba lagi.";
    case 503:
      return "Layanan sedang tidak tersedia. Data belum dapat diperbarui.";
    default:
      return "Permintaan belum berhasil. Coba lagi.";
  }
}

export type Page<T> = { items: T[]; next_cursor: string | null };
export type Session = {
  actor: { id: string; email: string };
  csrf_token: string;
  memberships: { location_id: string; role: "operator" | "viewer" }[];
};
export type Source = {
  source_id: string;
  kind: "observed" | "synthetic" | "derived";
  origin: string;
  version: string;
  license_status: string;
  acquired_at: string | null;
  content_hash: string | null;
  generator_run_id: string | null;
  parent_source_ids: string[];
  transformation_version: string | null;
};
export type Item = {
  item_id: string;
  name: string;
  unit: "kg" | "L" | "count";
  source_id: string;
  kg_per_unit: string | null;
};
export type Supplier = {
  supplier_id: string;
  code: string;
  name: string;
  active: boolean;
  created_at: string;
};
export type SupplierTerm = {
  term_id: string;
  item_id: string;
  supplier_id: string;
  lead_days: number;
  pack_qty: string;
  min_order_qty: string;
  shelf_life_days: number;
  unit_cost: number;
  currency: "IDR";
  source_id: string;
  active: boolean;
  version: number;
};
export type Batch = {
  batch_id: string;
  item_id: string;
  unit: string;
  received_on: string;
  expiry_on: string | null;
  eligibility: "eligible" | "blocked" | "unknown";
  physical_qty: string;
  usable_qty: string;
  source_id: string;
};
export type Inbound = {
  inbound_id: string;
  item_id: string;
  supplier_id: string | null;
  arrival_on: string;
  quantity: string;
  unit: string;
  expiry_on: string | null;
  status: "pending" | "confirmed" | "received";
  source_id: string;
  version: number;
  received_batch_id: string | null;
};
export type DemandRecord = {
  record_id: string;
  item_id: string;
  period: string;
  granularity: string;
  quantity: string;
  unit: string;
  target_kind: string;
  availability_flag: boolean | null;
  source_id: string;
  source_record_id: string;
  provenance: {
    kind: string;
    origin: string | null;
    version: string | null;
    generator_run_id: string | null;
  };
};
