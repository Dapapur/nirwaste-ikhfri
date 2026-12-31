"use client";

import { useState, type ReactNode } from "react";
import type { Icon } from "@phosphor-icons/react";
import { Dialog } from "@/components/shared/dialog";
import { ErrorNotice } from "@/components/shared/forms";
import { useWorkspace } from "@/features/workspace/provider";

/**
 * A button that opens one entry form beside the table it changes. A refused
 * save keeps the panel open with the reason, because the page behind is inert.
 */
export function ActionSheet({
  label,
  title = label,
  icon: ActionIcon,
  primary = false,
  children,
}: {
  label: string;
  title?: string;
  icon: Icon;
  primary?: boolean;
  children: (done: () => Promise<void>) => ReactNode;
}) {
  const { pageError, setPageError } = useWorkspace();
  const [open, setOpen] = useState(false);
  const toggle = (next: boolean) => {
    setPageError("");
    setOpen(next);
  };
  return (
    <>
      <button
        type="button"
        className={`button ${primary ? "primary" : "secondary"}`}
        onClick={() => toggle(true)}
      >
        <ActionIcon size={18} aria-hidden="true" />
        {label}
      </button>
      <Dialog side open={open} title={title} onClose={() => toggle(false)}>
        <div className="form-stack">
          <ErrorNotice error={pageError} />
          {children(async () => toggle(false))}
        </div>
      </Dialog>
    </>
  );
}
