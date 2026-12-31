"use client";

import { XIcon } from "@phosphor-icons/react";
import { useEffect, useId, useRef, type ReactNode } from "react";

/** Native modal: Escape closes it and focus returns to the control that opened it. */
export function Dialog({
  open,
  title,
  onClose,
  side = false,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  /** Docks to the right edge so the table behind it stays readable. */
  side?: boolean;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (open) ref.current?.showModal();
    else if (ref.current?.open) ref.current.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={`dialog ${side ? "side" : ""}`}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      {open && (
        <>
          <div className="dialog-head">
            <h2 id={titleId}>{title}</h2>
            {side && (
              <button
                type="button"
                className="icon-button"
                aria-label="Tutup panel"
                onClick={onClose}
              >
                <XIcon size={20} aria-hidden="true" />
              </button>
            )}
          </div>
          {children}
        </>
      )}
    </dialog>
  );
}
