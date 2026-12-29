import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, get, type Access, type Session } from "./api";

export const SessionContext = createContext<{ session: Session; signOut: () => void } | null>(null);

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("SessionContext is missing");
  return value;
}

const ORDER: Access[] = ["viewer", "reviewer", "admin"];
export function useCan(access: Access): boolean {
  return ORDER.indexOf(useSession().session.access) >= ORDER.indexOf(access);
}

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  updatedAt: number | null;
  reload: () => Promise<void>;
}

/** Load a resource and, with an interval, keep it fresh while the tab is visible. */
export function useResource<T>(path: string, intervalMs = 0): Loaded<T> {
  const { signOut } = useSession();
  const [state, setState] = useState<{ path: string; data: T | null; error: string | null; at: number | null }>({
    path,
    data: null,
    error: null,
    at: null,
  });
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    try {
      const data = await get<T>(path);
      if (ticket === latest.current) setState({ path, data, error: null, at: Date.now() });
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) return signOut();
      const error = cause instanceof Error ? cause.message : "Unknown error";
      // Keep data that was already shown, but only if it belongs to the same request.
      if (ticket === latest.current)
        setState((old) => ({ path, data: old.path === path ? old.data : null, error, at: old.at }));
    }
  }, [path, signOut]);

  useEffect(() => {
    const first = window.setTimeout(() => void reload(), 0);
    const timer = intervalMs
      ? window.setInterval(() => {
          if (!document.hidden) void reload();
        }, intervalMs)
      : 0;
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, [reload, intervalMs]);

  return { data: state.data, error: state.error, updatedAt: state.at, reload };
}
