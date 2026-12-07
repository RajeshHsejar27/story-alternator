import { useEffect, useState, useSyncExternalStore } from "react";

export interface Book {
  id: string;
  title: string;
  author: string;
  kind: string;
  last_node: string;
  last_at: number;
  branches: number;
}
export interface StoryNode {
  id: string;
  parent: string | null;
  pivot: number;
  title: string;
  origin: string;
  archived: number;
  saved: number;
}
export interface Passage {
  text: string;
  chapter: string;
  pos: number;
  count: number;
}
export interface Evidence {
  text: string;
  node: string;
  at: number;
}
export interface Provider {
  id: string;
  name: string;
  model: string;
  remote: boolean;
  configured?: boolean;
  saved_key?: boolean;
}
export interface Job {
  provider?: string;
  id: string;
  kind: string;
  state: string;
  error?: string;
  choice?: string;
  title?: string;
  book?: string;
  node?: string;
  at?: number;
  result?: { text?: string; book: string; node?: string; provider?: string; model?: string; title?: string };
}
export const base = "/api/v1";
// Finish position writes in reading order before fetching links that contain them.
let positionWrites: Promise<void> = Promise.resolve();
export function savePosition(path: string, at: number) {
  const write = positionWrites.then(async () => {
    await api(path + "/position", { ...json("PUT", { at }), keepalive: true });
  });
  positionWrites = write.catch(() => {});
  return write;
}
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  if (path === "/alterations" || path === "/books" || path.endsWith("/nodes"))
    await positionWrites;
  const response = await fetch(base + path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : `Request failed (${response.status}).`,
    );
  }
  return response.json();
}
export const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
export function useLoad<T>(path: string, version = 0) {
  const [record, set] = useState<{ path: string; value?: T; error?: string }>({
    path: "",
  });
  useEffect(() => {
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal })
      .then((value) => set({ path, value }))
      .catch((e) => {
        if (!controller.signal.aborted) set({ path, error: e.message });
      });
    return () => controller.abort();
  }, [path, version]);
  return record.path === path ? record : { path };
}
function subscribe(fn: () => void) {
  window.addEventListener("popstate", fn);
  return () => window.removeEventListener("popstate", fn);
}
export const useAddress = () =>
  useSyncExternalStore(subscribe, () => location.pathname + location.search);
export function go(path: string, replace = false) {
  if (location.pathname + location.search !== path) {
    if (replace) history.replaceState({}, "", path);
    else history.pushState({}, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
    window.scrollTo(0, 0);
  }
}
export const reader = (book: string, node: string, at = 0) =>
  `/books/${book}/read/${node}?at=${at}`;
export function preference(key: string, value?: string) {
  try {
    if (value !== undefined) localStorage.setItem("story." + key, value);
    return localStorage.getItem("story." + key);
  } catch {
    return null;
  }
}
