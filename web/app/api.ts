import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
export type Project = { id: string; name: string; description: string };
export type Audit = {
  id: string;
  action: string;
  target: string;
  created_at: string;
};
export type Stats = {
  memories: number;
  projects: number;
  integrations: number;
  pending: number;
  conflicts: number;
  categories: Record<string, number>;
  growth: Record<string, number>;
};
export type User = { id: string; email: string };
export async function api<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const file = body instanceof FormData;
  const response = await fetch("/api/v1" + path, {
    method,
    headers: {
      "X-Cortex": "1",
      ...(file ? {} : { "Content-Type": "application/json" }),
    },
    body: file ? body : JSON.stringify(body),
    cache: "no-store",
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    if (response.status === 401 && path === "/auth/me") return null as T;
    if (response.status === 401 && !path.startsWith("/auth/"))
      window.location.reload();
    const detail = result?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg).join(". ")
          : "Cortex is unavailable. Check your connection.",
    );
  }
  return result;
}
export function useRead<T>(path: string) {
  return useQuery({ queryKey: [path], queryFn: () => api<T>(path) });
}
export function useWrite<T = unknown>(onDone?: (value: T) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      path,
      body,
      method,
    }: {
      path: string;
      body?: unknown;
      method?: string;
    }) => api<T>(path, body, method),
    onSuccess: (value) => {
      onDone?.(value);
      void client.invalidateQueries();
    },
  });
}
