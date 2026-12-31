"use client";

import { useState } from "react";
import Image from "next/image";
import { EyeIcon, EyeSlashIcon } from "@phosphor-icons/react";
import { ErrorNotice, FormField } from "@/components/shared/forms";
import { useWorkspace } from "@/features/workspace/provider";

export type DemoPasswords = { operator: string; viewer: string };

export function LoginScreen({
  demoPasswords,
}: {
  demoPasswords?: DemoPasswords;
}) {
  const { login, loginError, busy } = useWorkspace();
  const [visible, setVisible] = useState(false);
  return (
    <main className="login">
      <div className="login-scene">
        <div className="login-frame">
          <Image
            src="/photography/login-produce.webp"
            alt=""
            fill
            sizes="(max-width: 640px) 99vh, max(100vw, 150vh)"
            preload
            fetchPriority="high"
          />
        </div>
      </div>
      <Image
        className="login-logo"
        src="/logo/nirwaste-lockup-white.svg"
        alt="NIRWASTE"
        width={172}
        height={26}
        loading="eager"
      />
      <p className="login-statement">
        <span>Buat setiap </span>
        <span>Komoditas </span>
        <span>berarti.</span>
      </p>
      <section className="login-desk" aria-labelledby="login-title">
        <form className="login-form" onSubmit={(event) => void login(event)}>
          <div className="login-heading">
            <h1 id="login-title">Masuk ke ruang kerja</h1>
            <p className="muted small">
              Akun dibuat oleh administrator lokasi Anda.
            </p>
          </div>
          <FormField label="Email">
            <input
              name="email"
              type="email"
              autoComplete="username"
              maxLength={320}
              required
              aria-describedby={loginError ? "login-error" : undefined}
            />
          </FormField>
          <div className="field">
            <label htmlFor="login-password">Kata sandi</label>
            <div className="password-control">
              <input
                id="login-password"
                name="password"
                type={visible ? "text" : "password"}
                autoComplete="current-password"
                required
                aria-describedby={loginError ? "login-error" : undefined}
              />
              <button
                type="button"
                aria-label="Tampilkan kata sandi"
                aria-pressed={visible}
                aria-controls="login-password"
                onClick={() => setVisible(!visible)}
              >
                {visible ? (
                  <EyeSlashIcon size={20} aria-hidden="true" />
                ) : (
                  <EyeIcon size={20} aria-hidden="true" />
                )}
              </button>
            </div>
          </div>
          <button className="button primary" disabled={busy}>
            {busy ? "Memeriksa akun…" : "Masuk"}
          </button>
          <div id="login-error">
            <ErrorNotice error={loginError} />
          </div>
        </form>
        {demoPasswords && (
          <details className="demo-access disclosure">
            <summary>Akun demo lokal</summary>
            <dl>
              <div>
                <dt>
                  Operator<span>Kelola data dan putuskan proposal</span>
                </dt>
                <dd>
                  <code>demo@nirwaste.com</code>
                  <code>{demoPasswords.operator}</code>
                </dd>
              </div>
              <div>
                <dt>
                  Viewer<span>Lihat data dan bukti</span>
                </dt>
                <dd>
                  <code>viewer@nirwaste.com</code>
                  <code>{demoPasswords.viewer}</code>
                </dd>
              </div>
            </dl>
          </details>
        )}
      </section>
    </main>
  );
}
