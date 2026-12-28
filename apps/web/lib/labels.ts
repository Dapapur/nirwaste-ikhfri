const provenance: Record<string, string> = {
  synthetic: "Simulasi",
  observed: "Teramati",
  derived: "Turunan",
};
const targets: Record<string, string> = {
  simulated_demand: "Permintaan simulasi",
  sales: "Penjualan",
};
const measurements: Record<string, string> = {
  measured: "Terukur",
  estimated: "Estimasi",
  simulated: "Simulasi",
};
const statuses: Record<string, string> = {
  pending: "Menunggu keputusan",
  approved: "Disetujui",
  rejected: "Ditolak",
  expired: "Kedaluwarsa",
  stale: "Bukti berubah",
  available: "Tersedia",
  partial: "Sebagian tersedia",
  unavailable: "Tidak tersedia",
  feasible: "Layak",
  recommended: "Diusulkan",
  no_feasible_positive_order: "Tidak ada jumlah yang layak",
  unknown: "Tidak diketahui",
  at_risk: "Berisiko",
  already_expired: "Sudah kedaluwarsa",
  outside_horizon: "Di luar rentang",
  not_projected_at_risk: "Tidak diproyeksikan berisiko",
  eligible: "Layak",
  blocked: "Diblokir",
};
const notes: Record<string, string> = {
  "Metrics summarize persisted records; projections are not observed outcomes.":
    "Metrik merangkum catatan tersimpan. Proyeksi bukan hasil pengamatan.",
  "Procurement plans are estimates, not supplier orders or expenditure.":
    "Rencana pengadaan adalah estimasi, bukan pesanan atau pengeluaran.",
  "Expiry is the first unusable date.":
    "Tanggal kedaluwarsa adalah hari pertama bahan tidak dapat dipakai.",
  "Missing observation dates are not imputed.":
    "Tanggal tanpa catatan tidak diisi otomatis.",
  "No matching demand observations; unavailable is not zero.":
    "Tidak ada catatan permintaan yang cocok. Ini bukan nol.",
  "Waste records are counted once; linked discard movements are excluded.":
    "Setiap catatan limbah dihitung satu kali.",
  "Latest risk report is stale.":
    "Laporan risiko terakhir memakai data yang sudah berubah.",
  "No current-revision risk report in the requested period.":
    "Belum ada laporan risiko untuk data saat ini.",
  "No current-revision forecast run in the requested period.":
    "Belum ada prediksi untuk data saat ini.",
  "Latest procurement plan is stale.":
    "Rencana pengadaan terakhir memakai data yang sudah berubah.",
  "No current-revision procurement plan in the requested period.":
    "Belum ada rencana pengadaan untuk data saat ini.",
  "Proposal states are not supplier orders or payments.":
    "Status proposal bukan pesanan atau pembayaran.",
  "Human decisions record intent only; no purchasing or payment is implied.":
    "Keputusan hanya mencatat persetujuan atau penolakan.",
  active_supplier_term_unavailable: "Syarat pemasok aktif belum tersedia.",
  forecast_unavailable: "Prediksi tidak tersedia.",
  inventory_or_forecast_projection_unavailable:
    "Proyeksi persediaan atau permintaan tidak tersedia.",
  no_feasible_positive_order_within_constraints_and_budget:
    "Tidak ada jumlah yang memenuhi kendala dan sisa anggaran.",
  shortage_before_supplier_arrival_cannot_be_resolved_by_order:
    "Kekurangan sebelum barang tiba tidak dapat ditutup oleh pesanan ini.",
  no_supplier_order_or_payment_created:
    "Tidak ada pesanan atau pembayaran yang dibuat.",
  not_food_safety_certification: "Bukan sertifikasi keamanan pangan.",
  projected_not_recorded_waste:
    "Proyeksi kedaluwarsa bukan limbah yang sudah tercatat.",
  projected_quantities_are_not_recorded_waste:
    "Proyeksi kedaluwarsa bukan limbah yang sudah tercatat.",
  future_actual_demand_not_used:
    "Permintaan aktual setelah batas riwayat tidak dipakai.",
  sequential_priority_heuristic_not_global_optimum:
    "Jumlah disusun menurut urutan prioritas dan belum tentu optimum menyeluruh.",
  supplier_price_is_snapshot_evidence_not_a_quote_or_purchase_commitment:
    "Harga berasal dari catatan tersimpan, bukan penawaran pemasok.",
  terminal_stock_and_waste_beyond_forecast_horizon_unknown:
    "Stok dan limbah setelah rentang prediksi tidak diketahui.",
  already_expired_at_cutoff: "Sudah kedaluwarsa pada tanggal acuan.",
  eligibility_or_expiry_unknown: "Kelayakan atau batas pakai tidak diketahui.",
  inbound_eligibility_or_expiry_unknown:
    "Kelayakan atau batas pakai barang masuk tidak diketahui.",
  inbound_expired_before_cutoff:
    "Barang masuk kedaluwarsa sebelum tanggal acuan.",
};

const models: Record<string, string> = {
  last_observation_naive: "Pengamatan terakhir",
};

const read = (map: Record<string, string>, value: string) =>
  map[value] ?? value.replaceAll("_", " ");

export const provenanceLabel = (value: unknown) =>
  provenance[String(value)] ?? "Gabungan sumber";
export const targetLabel = (value: string) => read(targets, value);
export const measurementLabel = (value: string | null | undefined) =>
  value ? read(measurements, value) : "Belum ada catatan";
/** Describes one recorded-waste metric without implying a source when none exists. */
export const wasteSourceLabel = (
  provenance: Record<string, string | number | boolean | null>,
) =>
  provenance.measurement_kind
    ? `${measurementLabel(String(provenance.measurement_kind))}, asal data ${provenanceLabel(provenance.kind).toLowerCase()}`
    : "Belum ada catatan";
export const statusLabel = (value: string) => read(statuses, value);
/** Unmapped server notes stay visible in their original wording. */
export const noteLabel = (value: string) => read(notes, value);
export const modelLabel = (source: {
  model: string;
  model_version: string;
  provisional: boolean;
}) =>
  `${models[source.model] ?? source.model}, ${source.model_version}${source.provisional ? " (sementara)" : ""}`;
