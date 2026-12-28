const messages: Record<string, string> = {
  "Supplier identity conflicts with existing data":
    "Kode pemasok ini sudah dipakai. Gunakan kode lain.",
  "Insufficient batch stock":
    "Jumlah melebihi stok batch. Periksa sisa stok lalu coba lagi.",
  "Waste quantity exceeds remaining physical stock":
    "Jumlah dibuang melebihi sisa stok fisik batch.",
  "Batch unit does not match item unit": "Satuan harus sama dengan bahan.",
  "Inbound unit does not match item unit": "Satuan harus sama dengan bahan.",
  "Movement unit does not match batch item": "Satuan harus sama dengan bahan.",
  "Waste unit does not match batch item": "Satuan harus sama dengan bahan.",
  "received_on must be before expiry_on":
    "Tanggal diterima harus sebelum hari pertama tidak dapat dipakai.",
  "arrival_on must be before expiry_on":
    "Tanggal kedatangan harus sebelum hari pertama tidak dapat dipakai.",
  "Only confirmed inbound can be received":
    "Hanya barang masuk terkonfirmasi yang dapat diterima.",
  "Inbound is not currently eligible for receipt":
    "Barang masuk ini belum dapat diterima.",
  "Inbound version is stale": "Barang masuk sudah berubah. Muat ulang halaman.",
  "Supplier term version is stale":
    "Syarat pemasok sudah berubah. Muat ulang halaman.",
  "Inactive suppliers cannot have active terms":
    "Pemasok nonaktif tidak dapat memiliki syarat aktif.",
  "Inactive suppliers cannot receive new terms":
    "Pemasok nonaktif tidak dapat menerima syarat baru.",
  "CSV is missing required demand columns":
    "Berkas CSV tidak memiliki semua kolom permintaan yang wajib.",
  "Procurement plan already has a proposal":
    "Rencana ini sudah memiliki proposal.",
  "Procurement plan has expired":
    "Rencana sudah kedaluwarsa. Hitung rencana baru.",
  "Proposal already has a terminal decision": "Proposal ini sudah diputuskan.",
  "Proposal version is stale": "Proposal sudah berubah. Periksa versi terbaru.",
  "PROPOSAL_EXPIRED: Proposal has expired":
    "Masa berlaku proposal sudah lewat.",
  "STALE_PROPOSAL: Create a new procurement plan":
    "Data lokasi sudah berubah. Hitung rencana baru.",
  "STALE_PROPOSAL: Re-evaluate the proposal":
    "Data lokasi sudah berubah. Proposal tidak dapat disetujui.",
};

/** Unmapped server messages stay in their original wording. */
export const serverMessage = (message: string) => messages[message] ?? message;
