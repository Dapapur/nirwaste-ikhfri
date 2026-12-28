"use client";

import { useState } from "react";
import Image from "next/image";
import { EyeIcon, EyeSlashIcon } from "@phosphor-icons/react";
import { ErrorNotice, FormField } from "@/components/shared/forms";
import { useWorkspace } from "@/features/workspace/provider";

export function LoginScreen() {
  const { login, loginError, busy } = useWorkspace();
  const [visible, setVisible] = useState(false);
  return (
    <main className="login">
      <div className="login-visual">
        <Image
          src="/photography/vegetables.jpg"
          alt=""
          fill
          sizes="(max-width: 860px) 100vw, 75vw"
          preload
          fetchPriority="high"
        />
        <p>
          Keputusan <br />
          lebih baik. <br />
          Lebih sedikit <br />
          yang terbuang.
        </p>
      </div>
      <section className="login-desk">
        <Image
          className="login-logo"
          src="/logo/nirwaste-lockup.svg"
          alt="NIRWASTE"
          width={186}
          height={28}
          loading="eager"
        />
        <form className="form-stack" onSubmit={(event) => void login(event)}>
          <h1>Masuk ke ruang kerja</h1>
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
          <div id="login-error">
            <ErrorNotice error={loginError} />
          </div>
          <button className="button primary" disabled={busy}>
            {busy ? "Memeriksa akun…" : "Masuk"}
          </button>
        </form>
        <p className="muted small">
          Akun dibuat oleh administrator lokasi Anda.
        </p>
      </section>
    </main>
  );
}
