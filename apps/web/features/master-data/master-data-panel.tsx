import { useState } from "react";
import { Segmented } from "@/components/shared/forms";
import type { SharedPage } from "@/features/workspace/types";
import { ItemsSection } from "@/features/master-data/items-section";
import { SuppliersSection } from "@/features/master-data/suppliers-section";
import { TermsSection } from "@/features/master-data/terms-section";
import { SourcesSection } from "@/features/master-data/sources-section";

export function MasterDataPanel(props: SharedPage) {
  const [section, setSection] = useState<
    "items" | "suppliers" | "terms" | "sources"
  >("items");
  return (
    <>
      <Segmented
        legend="Jenis data master"
        hideLegend
        name="master-section"
        value={section}
        onChange={setSection}
        options={[
          ["items", "Bahan"],
          ["suppliers", "Pemasok"],
          ["terms", "Syarat pemasok"],
          ["sources", "Sumber data"],
        ]}
      />
      <div className={`workspace ${props.canWrite ? "" : "single"}`}>
        {section === "items" && <ItemsSection {...props} />}
        {section === "suppliers" && <SuppliersSection {...props} />}
        {section === "terms" && <TermsSection {...props} />}
        {section === "sources" && <SourcesSection {...props} />}
      </div>
    </>
  );
}
