export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Health = { status: string };

export async function getHealth(): Promise<Health> {
  const r = await fetch(`${API_URL}/health`);
  if (!r.ok) throw new Error(`API ${r.status}`);
  return r.json();
}
