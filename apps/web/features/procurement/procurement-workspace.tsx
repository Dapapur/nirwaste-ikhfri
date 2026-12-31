"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, request } from "@/app/lib/api";
import { PageHeader } from "@/components/layout/page-header";
import { ErrorNotice, SuccessNotice } from "@/components/shared/forms";
import { Tabs } from "@/components/shared/tabs";
import type {
  AnalysisProps,
  Decision,
  Plan,
  Proposal,
  Supplier,
  SupplierTermRef,
} from "@/features/analysis/types";
import { useEvidence } from "@/features/analysis/use-evidence";
import { useIdempotentPost } from "@/features/analysis/use-idempotent-post";
import type { DecisionAction } from "@/features/procurement/decision-dialog";
import { PlanComposer } from "@/features/procurement/plan-composer";
import { ProposalReview } from "@/features/procurement/proposal-review";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const REVISION_CHECK_MS = 5_000;

export function ProcurementWorkspace({
  locationId,
  csrfToken,
  canWrite,
  items,
}: AnalysisProps) {
  const base = `/api/v1/locations/${encodeURIComponent(locationId)}`;
  const evidence = useEvidence(locationId, items);
  const post = useIdempotentPost(csrfToken);
  const [tab, setTab] = useState<"review" | "compose">("review");
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [suppliers, setSuppliers] = useState<Supplier[] | null>(null);
  const [supplierTerms, setSupplierTerms] = useState<SupplierTermRef[] | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const inspection = useRef(0);
  const itemName = useCallback(
    (itemId: string) =>
      items.find((item) => item.item_id === itemId)?.name ?? itemId,
    [items],
  );

  const loadProposals = useCallback(async () => {
    const result = await request<{ items: Proposal[] }>(
      `${base}/proposals?limit=100`,
    );
    setProposals(result.items);
    return result.items;
  }, [base]);

  const inspect = useCallback(
    async (proposalId: string) => {
      const current = ++inspection.current;
      setLoading(true);
      setError("");
      try {
        const detail = await request<Proposal>(
          `${base}/proposals/${encodeURIComponent(proposalId)}`,
        );
        const linked = await request<Plan>(
          `${base}/procurement-plans/${encodeURIComponent(detail.plan_id)}`,
        );
        if (current !== inspection.current) return;
        setProposal(detail);
        setPlan(linked);
      } catch (cause) {
        if (current === inspection.current)
          setError(
            cause instanceof Error
              ? cause.message
              : "Detail proposal tidak dapat dimuat.",
          );
      } finally {
        if (current === inspection.current) setLoading(false);
      }
    },
    [base],
  );

  useEffect(() => {
    const task = window.setTimeout(async () => {
      try {
        const rows = await loadProposals();
        const linked = new URLSearchParams(window.location.search).get(
          "proposal_id",
        );
        const first =
          linked && UUID.test(linked)
            ? linked
            : (rows.find((row) => row.status === "pending") ?? rows[0])
                ?.proposal_id;
        if (first) await inspect(first);
        else setLoading(false);
      } catch (cause) {
        setError(
          cause instanceof Error
            ? cause.message
            : "Data pengadaan tidak dapat dimuat.",
        );
        setLoading(false);
      }
    }, 0);
    return () => window.clearTimeout(task);
  }, [inspect, loadProposals]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      request<{ items: Supplier[] }>(`${base}/suppliers?limit=100`),
      Promise.all(
        items.map((item) =>
          request<{ items: SupplierTermRef[] }>(
            `${base}/supplier-terms?item_id=${item.item_id}`,
          ),
        ),
      ),
    ])
      .then(([supplierPage, termPages]) => {
        if (!active) return;
        setSuppliers(supplierPage.items);
        setSupplierTerms(termPages.flatMap((page) => page.items));
      })
      .catch((cause: unknown) => {
        if (active)
          setError(
            cause instanceof Error
              ? cause.message
              : "Data pemasok tidak dapat dimuat.",
          );
      });
    return () => {
      active = false;
    };
  }, [base, items]);

  useEffect(() => {
    if (proposal?.status !== "pending") return;
    let active = true;
    const refresh = async () => {
      try {
        const latest = await request<Proposal>(
          `${base}/proposals/${proposal.proposal_id}`,
        );
        if (!active) return;
        setProposal(latest);
        if (latest.status !== proposal.status) await loadProposals();
      } catch {
        /* Keep existing evidence visible; the server still validates a decision. */
      }
    };
    const expiryCheck = window.setTimeout(
      refresh,
      Math.max(0, Date.parse(proposal.expires_at) - Date.now()),
    );
    const revisionCheck = window.setInterval(refresh, REVISION_CHECK_MS);
    return () => {
      active = false;
      window.clearTimeout(expiryCheck);
      window.clearInterval(revisionCheck);
    };
  }, [base, loadProposals, proposal]);

  async function reload() {
    setError("");
    try {
      await loadProposals();
      if (proposal) await inspect(proposal.proposal_id);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Proposal gagal dimuat.",
      );
    }
  }

  async function propose(source: Plan) {
    if (!canWrite || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await post<Proposal>(
        "proposal-create",
        `${base}/proposals`,
        { plan_id: source.plan_id },
      );
      await Promise.all([loadProposals(), inspect(created.proposal_id)]);
      setTab("review");
      setNotice("Proposal dibuat dan menunggu keputusan operator.");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409)
        await loadProposals().catch(() => undefined);
      setError(
        cause instanceof Error
          ? cause.message
          : "Proposal belum berhasil dibuat.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function decide(action: DecisionAction, reason: string) {
    if (!proposal || !canWrite || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await post<Decision>(
        `proposal-${proposal.proposal_id}-decision`,
        `${base}/proposals/${proposal.proposal_id}/decision`,
        {
          action,
          expected_version: proposal.version,
          reason: reason.trim() || null,
        },
      );
      await Promise.all([loadProposals(), inspect(proposal.proposal_id)]);
      setNotice(
        `${result.action === "approve" ? "Persetujuan" : "Penolakan"} tersimpan. Tidak ada pesanan atau perubahan stok yang dibuat.`,
      );
    } catch (cause) {
      // Show what the server holds now, then why the decision was refused.
      await Promise.all([
        loadProposals().catch(() => undefined),
        inspect(proposal.proposal_id),
      ]);
      setError(
        cause instanceof Error
          ? cause.message
          : "Keputusan tidak dapat disimpan.",
      );
    } finally {
      setBusy(false);
    }
  }

  const context = { itemName, suppliers, supplierTerms };
  const review = (
    <ProposalReview
      {...{
        proposals,
        proposal,
        plan,
        loading,
        busy,
        canWrite,
        inspect,
        reload,
        decide,
        context,
      }}
    />
  );
  return (
    <>
      <PageHeader title="Pengadaan" />
      <div className="notice-dock">
        <ErrorNotice error={error} />
        <SuccessNotice value={notice} />
      </div>
      {canWrite ? (
        <Tabs
          id="procurement"
          label="Bagian pengadaan"
          value={tab}
          onChange={setTab}
          options={[
            ["review", "Tinjau proposal"],
            ["compose", "Susun rencana"],
          ]}
        >
          {tab === "review" ? (
            review
          ) : (
            <PlanComposer
              {...{ base, items, evidence, post, context, propose }}
              proposing={busy}
            />
          )}
        </Tabs>
      ) : (
        review
      )}
    </>
  );
}
