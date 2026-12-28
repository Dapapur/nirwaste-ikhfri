import { useCallback, useRef } from "react";
import { request } from "@/app/lib/api";

/** An unchanged retry of the same action reuses its key, so it cannot run twice. */
export function useIdempotentPost(csrfToken: string) {
  const keys = useRef(new Map<string, { fingerprint: string; key: string }>());
  return useCallback(
    async <T>(name: string, url: string, body: unknown): Promise<T> => {
      const fingerprint = JSON.stringify(body);
      const previous = keys.current.get(name);
      const key =
        previous?.fingerprint === fingerprint
          ? previous.key
          : crypto.randomUUID();
      keys.current.set(name, { fingerprint, key });
      const value = await request<T>(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
          "Idempotency-Key": key,
        },
        body: fingerprint,
      });
      keys.current.delete(name);
      return value;
    },
    [csrfToken],
  );
}
