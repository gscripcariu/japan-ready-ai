import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { WorkspaceView } from "@/components/workspace/WorkspaceView";

export const metadata: Metadata = { title: "Workspace" };

export default function WorkspacePage() {
  return (
    <Suspense fallback={<div className="py-16 text-center"><Spinner label="Opening workspace…" /></div>}>
      <WorkspaceView />
    </Suspense>
  );
}
