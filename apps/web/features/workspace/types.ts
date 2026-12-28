import type { Dispatch, FormEvent, SetStateAction } from "react";
import type {
  Batch,
  DemandRecord,
  Inbound,
  Item,
  Session,
  Source,
  Supplier,
  SupplierTerm,
} from "@/app/lib/api";

export type Metrics = {
  metrics: {
    name: string;
    value: string | number | null;
    unit: string;
    status: string;
    provenance: Record<string, string | null>;
    limitations: string[];
    item_id?: string;
  }[];
};

export type SharedPage = {
  base: string;
  canWrite: boolean;
  sources: Source[];
  items: Item[];
  suppliers: Supplier[];
  terms: SupplierTerm[];
  batches: Batch[];
  inbounds: Inbound[];
  metrics: Metrics["metrics"];
  selectedItem: string;
  setSelectedItem: (value: string) => void;
  busy: boolean;
  submit: (
    event: FormEvent<HTMLFormElement>,
    key: string,
    path: string,
    method: string,
    build: (data: FormData) => unknown,
    success: string,
    after?: () => Promise<unknown>,
  ) => Promise<void>;
  send: <T>(
    path: string,
    method: string,
    body: unknown,
    formId: string,
  ) => Promise<T>;
  setPageError: (value: string) => void;
  setStatusMessage: (value: string) => void;
  refresh: () => Promise<void>;
  loadData: () => Promise<void>;
  todayDate: string;
};

export type DemandProps = Pick<
  SharedPage,
  | "base"
  | "canWrite"
  | "sources"
  | "items"
  | "selectedItem"
  | "setSelectedItem"
  | "setPageError"
  | "busy"
> & {
  pageLoading: boolean;
  demand: DemandRecord[];
  from: string;
  to: string;
  setFrom: (value: string) => void;
  setTo: (value: string) => void;
  nextCursor: string | null;
  setNextCursor: (value: string | null) => void;
  setDemand: (value: DemandRecord[]) => void;
  importFile: (event: FormEvent<HTMLFormElement>) => Promise<void>;
};

export type WasteProps = Pick<
  SharedPage,
  | "base"
  | "canWrite"
  | "sources"
  | "items"
  | "batches"
  | "metrics"
  | "selectedItem"
  | "setSelectedItem"
  | "busy"
  | "submit"
  | "refresh"
  | "todayDate"
>;

export type WorkspaceContextValue = {
  pathname: string;
  session: Session | null;
  loadingSession: boolean;
  loginError: string;
  busy: boolean;
  selectedLocation: string;
  sources: Source[];
  items: Item[];
  suppliers: Supplier[];
  terms: SupplierTerm[];
  batches: Batch[];
  inbounds: Inbound[];
  demand: DemandRecord[];
  metrics: Metrics["metrics"];
  nextCursor: string | null;
  selectedItem: string;
  statusMessage: string;
  pageError: string;
  pageLoading: boolean;
  todayDate: string;
  from: string;
  to: string;
  currentRole: "operator" | "viewer";
  canWrite: boolean;
  base: string;
  setSelectedLocation: Dispatch<SetStateAction<string>>;
  setSelectedItem: (value: string) => void;
  setPageError: (value: string) => void;
  setStatusMessage: (value: string) => void;
  setFrom: (value: string) => void;
  setTo: (value: string) => void;
  setNextCursor: (value: string | null) => void;
  setDemand: (value: DemandRecord[]) => void;
  loadData: () => Promise<void>;
  refresh: () => Promise<void>;
  submit: SharedPage["submit"];
  send: SharedPage["send"];
  importFile: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  login: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  logout: () => Promise<void>;
};
