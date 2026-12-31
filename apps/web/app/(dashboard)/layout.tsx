import type { ReactNode } from "react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { WorkspaceProvider } from "@/features/workspace/provider";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const demoPasswords =
    process.env.NODE_ENV === "development" &&
    process.env.NIRWASTE_LOCAL_DEMO === "1" &&
    process.env.NIRWASTE_DEMO_OPERATOR_PASSWORD &&
    process.env.NIRWASTE_DEMO_VIEWER_PASSWORD
      ? {
          operator: process.env.NIRWASTE_DEMO_OPERATOR_PASSWORD,
          viewer: process.env.NIRWASTE_DEMO_VIEWER_PASSWORD,
        }
      : undefined;
  return (
    <WorkspaceProvider>
      <DashboardShell demoPasswords={demoPasswords}>{children}</DashboardShell>
    </WorkspaceProvider>
  );
}
