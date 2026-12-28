export const toolLabels: Record<string, [label: string, detail: string]> = {
  get_inventory: ["Persediaan", "Batch, stok layak pakai, dan syarat pemasok"],
  forecast_demand: ["Prediksi permintaan", "Permintaan per bahan dan modelnya"],
  analyze_waste_risk: [
    "Risiko limbah",
    "Proyeksi kedaluwarsa dan permintaan tak terpenuhi",
  ],
  recommend_procurement: [
    "Rencana pengadaan",
    "Jumlah pesan sesuai anggaran dan batas operator",
  ],
  get_metrics: ["Metrik operasional", "Ringkasan catatan pada satu periode"],
  create_proposal: ["Proposal", "Usulan yang menunggu keputusan operator"],
};

export const failureLabels: Record<string, string> = {
  provider_not_configured: "Layanan Gemini belum dikonfigurasi di server ini.",
  provider_unavailable: "Layanan Gemini tidak dapat dihubungi.",
  provider_timeout: "Layanan Gemini tidak menjawab tepat waktu.",
  provider_rate_limited: "Batas pemakaian Gemini tercapai. Coba lagi nanti.",
  provider_authentication_failed:
    "Gemini menolak kredensial server. Hubungi administrator.",
  provider_request_invalid: "Gemini menolak bentuk permintaan.",
  provider_malformed_response: "Jawaban Gemini tidak dapat dibaca.",
  execution_deadline_exceeded: "Batas waktu pemeriksaan terlampaui.",
  tool_call_limit_exceeded: "Batas jumlah pemeriksaan tercapai.",
  provider_request_limit_exceeded:
    "Batas jumlah permintaan ke Gemini tercapai.",
  proposal_inputs_missing:
    "Proposal memerlukan anggaran, urutan prioritas, dan pembelian maksimum tiap bahan.",
  tool_execution_failed: "Salah satu pemeriksaan gagal.",
  tool_unavailable: "Data untuk pemeriksaan ini tidak tersedia.",
  database_unavailable: "Basis data tidak dapat dihubungi.",
};

/** Fixed server sentences only; any other answer is shown exactly as received. */
export const answerLabels: Record<string, string> = {
  "A pending proposal is ready for human review. No supplier order was placed.":
    "Proposal siap ditinjau. Tidak ada pesanan yang dikirim ke pemasok.",
  "NIRWASTE assistant is unavailable until Gemini is configured.":
    "Asisten belum dapat dijalankan. Prediksi, risiko, dan pengadaan tetap dapat dipakai dari menu.",
  "Verified results are available below.":
    "Hasil terverifikasi tersedia di bawah ini.",
  "A proposal requires an explicit budget, complete item priority, and a maximum quantity for every prioritized item.":
    "Proposal memerlukan anggaran, urutan prioritas, dan pembelian maksimum tiap bahan.",
  "The requested outcome is incomplete; review verified results and limitations below.":
    "Permintaan belum selesai seluruhnya. Periksa hasil terverifikasi dan batasannya di bawah ini.",
  "NIRWASTE assistant could not complete the request. Review the limitations below.":
    "Asisten tidak dapat menyelesaikan permintaan ini.",
};
