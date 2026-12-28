import { useState } from "react";
import { FormField } from "@/components/shared/forms";
import { Tabs } from "@/components/shared/tabs";
import { InboundPanel } from "@/features/inbound/inbound-panel";
import { StockPanel } from "@/features/inventory/stock-panel";
import { MasterDataPanel } from "@/features/master-data/master-data-panel";
import { ItemSelect } from "@/features/master-data/selectors";
import type { SharedPage } from "@/features/workspace/types";

export function InventoryPage(props: SharedPage) {
  const [tab, setTab] = useState<"stock" | "inbound" | "master">("stock");
  return (
    <>
      {props.items.length > 0 && (
        <div className="filters">
          <FormField label="Bahan" wide>
            <ItemSelect
              items={props.items}
              value={props.selectedItem}
              onChange={props.setSelectedItem}
            />
          </FormField>
        </div>
      )}
      <Tabs
        id="inventory"
        label="Bagian persediaan"
        value={tab}
        onChange={setTab}
        options={[
          ["stock", "Stok dan batch"],
          ["inbound", "Barang masuk"],
          ["master", "Data master"],
        ]}
      >
        {tab === "stock" && <StockPanel {...props} />}
        {tab === "inbound" && <InboundPanel {...props} />}
        {tab === "master" && <MasterDataPanel {...props} />}
      </Tabs>
    </>
  );
}
