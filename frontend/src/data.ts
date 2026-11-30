import { useEffect, useState } from "react";
import type { Analysis, DataIndex } from "./types";

// Precomputed results ship with the site under public/data, so the app works as a static
// site. Run the FastAPI server to compute fresh results instead (see README).
const DATA_ROOT = `${import.meta.env.BASE_URL}data`;

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${DATA_ROOT}/${path}`);
  if (!res.ok) throw new Error(`Could not load ${path} (${res.status})`);
  return res.json() as Promise<T>;
}

export const loadIndex = () => getJson<DataIndex>("index.json");
export const loadAnalysis = (year: number | string, slug: string) =>
  getJson<Analysis>(`${year}/${slug}.json`);

type State<T> = { data?: T; error?: string; loading: boolean };

/** Run an async loader whenever `key` changes. */
export function useLoad<T>(loader: () => Promise<T>, key: string): State<T> {
  const [state, setState] = useState<State<T>>({ loading: true });
  useEffect(() => {
    let live = true;
    setState({ loading: true });
    loader()
      .then((data) => live && setState({ data, loading: false }))
      .catch((e: Error) => live && setState({ error: e.message, loading: false }));
    return () => {
      live = false;
    };
  }, [key]); // `loader` is recreated each render; `key` says when to reload.
  return state;
}
