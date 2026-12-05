import { useEffect, useRef, useState } from "react";

/** undefined while loading, null when the file is missing or not JSON. */
export function useOptionalJson<T>(url: string | null, parse: (raw: unknown) => T | null): T | null | undefined {
  const parseRef = useRef(parse);
  parseRef.current = parse;
  const [value, setValue] = useState<T | null | undefined>(undefined);
  useEffect(() => {
    if (!url) {
      setValue(null);
      return;
    }
    let cancel = false;
    setValue(undefined);
    fetch(url, { cache: "no-store" })
      .then(async (response) => {
        const type = response.headers.get("content-type") ?? "";
        if (!response.ok || type.includes("text/html")) {
          if (!cancel) setValue(null);
          return;
        }
        const parsed = parseRef.current(await response.json());
        if (!cancel) setValue(parsed);
      })
      .catch(() => {
        if (!cancel) setValue(null);
      });
    return () => {
      cancel = true;
    };
  }, [url]);
  return value;
}
