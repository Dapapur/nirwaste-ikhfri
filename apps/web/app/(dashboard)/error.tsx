"use client";

export default function DashboardError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <section className="sheet form-stack" role="alert">
      <h2>Halaman belum dapat ditampilkan</h2>
      <p className="muted">
        Data yang sudah tersimpan tidak berubah. Muat ulang untuk mencoba lagi.
      </p>
      <button className="button secondary" onClick={reset}>
        Muat ulang halaman
      </button>
    </section>
  );
}
