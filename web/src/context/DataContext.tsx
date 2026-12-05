import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { loadCatalog } from "../lib/loadCatalog";
import type { Catalog } from "../types";

const CatalogContext = createContext<Catalog | null>(null);

export function useCatalog(): Catalog {
  const value = useContext(CatalogContext);
  if (!value) throw new Error("Catalog is not loaded yet.");
  return value;
}

export function DataGate({ children }: { children: (catalog: Catalog) => ReactNode }) {
  const [state, setState] = useState<{ status: "loading" } | { status: "error"; message: string } | { status: "ready"; catalog: Catalog }>(
    { status: "loading" },
  );

  useEffect(() => {
    let cancel = false;
    loadCatalog().then(
      (catalog) => {
        if (!cancel) setState({ status: "ready", catalog });
      },
      (error: unknown) => {
        if (!cancel) {
          setState({
            status: "error",
            message: error instanceof Error ? error.message : "Could not load project data.",
          });
        }
      },
    );
    return () => {
      cancel = true;
    };
  }, []);

  if (state.status === "loading") {
    return (
      <div className="boot">
        <p className="boot-mark">Relance</p>
        <p>Loading the capital portfolio…</p>
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div className="boot">
        <p className="boot-mark">Relance</p>
        <p className="boot-error">{state.message}</p>
      </div>
    );
  }
  return <CatalogContext.Provider value={state.catalog}>{children(state.catalog)}</CatalogContext.Provider>;
}
