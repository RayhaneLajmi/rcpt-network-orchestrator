export type Role = "admin" | "operator" | "viewer";
export interface User { id: number; username: string; role: Role; is_active: boolean; must_change_password: boolean; created_at: string | null; last_login_at: string | null }
export interface Customer { id: number; name: string; email: string | null; company: string | null }
export interface Device { id: number; hostname: string; ip_address: string; vendor: string; is_online: boolean; customer_id: number | null; ssh_username: string | null; ssh_port: number | null; has_credentials: boolean }
export interface Item { id: number; serial_number: string; model_name: string; vendor: string; status: string }
export interface Order { id: number; customer_id: number | null; device_id: number | null; title: string; description: string | null; status: string; interface_name: string; target_ip: string; subnet_mask: string; vlan_id: number; vlan_name: string }
export interface Log { id: number; timestamp: string | null; service_order_id: number | null; device_id: number | null; target_hostname: string; vendor: string; sha256_hash: string; status: string; performed_by: string | null }
export interface SecEvent { id: number; timestamp: string | null; username: string; event: string; ip: string; detail: string }
export interface Dashboard { devices_total: number; devices_online: number; customers_total: number; inventory_total: number; orders_by_status: Record<string, number>; deployments_total: number; deployments_failed: number; snapshots_total: number; recent_deployments: Log[] }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

let onUnauthorized: () => void = () => {};
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn; };

function messageFrom(body: any, fallback: string): string {
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => (e.msg || "").replace(/^Value error, /, "")).filter(Boolean).join("; ") || fallback;
  return fallback;
}

export async function api<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-RCPT-CSRF": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/login")) onUnauthorized();
    throw new ApiError(res.status, messageFrom(data, `Request failed (${res.status})`));
  }
  return data as T;
}

export const get = <T,>(p: string) => api<T>("GET", p);
export const post = <T,>(p: string, b?: unknown) => api<T>("POST", p, b ?? {});
export const put = <T,>(p: string, b: unknown) => api<T>("PUT", p, b);
export const patch = <T,>(p: string, b: unknown) => api<T>("PATCH", p, b);
export const del = <T,>(p: string) => api<T>("DELETE", p);

export const rank: Record<Role, number> = { viewer: 1, operator: 2, admin: 3 };

export interface Snapshot { id: number; created_at: string | null; device_id: number | null; target_hostname: string; vendor: string; sha256_hash: string }
export interface SerialPort { port: string; description: string; hwid: string }
