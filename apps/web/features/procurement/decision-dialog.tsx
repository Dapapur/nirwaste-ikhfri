import { useState } from "react";
import { Dialog } from "@/components/shared/dialog";
import { FormField } from "@/components/shared/forms";
import { IngredientName } from "@/components/shared/ingredient";
import type { Plan } from "@/features/analysis/types";
import { money, quantity } from "@/lib/format";

export type DecisionAction = "approve" | "reject";

export function DecisionDialog({
  action,
  plan,
  itemName,
  busy,
  onClose,
  onDecide,
}: {
  action: DecisionAction | null;
  plan: Plan | null;
  itemName: (itemId: string) => string;
  busy: boolean;
  onClose: () => void;
  onDecide: (action: DecisionAction, reason: string) => Promise<void>;
}) {
  const [reason, setReason] = useState("");
  const approving = action === "approve";
  return (
    <Dialog
      open={action !== null}
      title={approving ? "Setujui proposal ini?" : "Tolak proposal ini?"}
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      <form
        className="form-stack"
        onSubmit={(event) => {
          event.preventDefault();
          if (action) void onDecide(action, reason).then(() => setReason(""));
        }}
      >
        {plan && (
          <ul className="rows">
            {plan.lines
              .filter((line) => Number(line.quantity ?? 0) > 0)
              .map((line) => (
                <li key={line.item_id}>
                  <IngredientName name={itemName(line.item_id)} />
                  <strong>
                    {quantity(line.quantity, line.unit)}
                    <small>{money(line.cost_idr)}</small>
                  </strong>
                </li>
              ))}
            <li>
              <span>Estimasi total</span>
              <strong>
                {money(plan.total_cost_idr)}
                <small>dari anggaran {money(plan.budget_idr)}</small>
              </strong>
            </li>
          </ul>
        )}
        <p>
          {approving
            ? "Persetujuan dicatat atas nama Anda dan tidak dapat diubah. Tidak ada pesanan, pembayaran, atau perubahan stok yang dibuat."
            : "Penolakan dicatat atas nama Anda dan tidak dapat diubah. Stok dan rencana tetap seperti semula."}
        </p>
        <FormField label="Catatan (opsional)">
          <textarea
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </FormField>
        <div className="actions">
          <button
            type="button"
            className="button secondary"
            onClick={onClose}
            disabled={busy}
          >
            Batal
          </button>
          <button
            className={`button ${approving ? "primary" : "destructive"}`}
            disabled={busy}
          >
            {busy
              ? "Menyimpan…"
              : approving
                ? "Setujui proposal"
                : "Tolak proposal"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
