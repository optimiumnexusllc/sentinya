/** File d'envois terrain stockée dans IndexedDB : survit aux coupures, aux redémarrages et au mode avion. */
import { API_URL, getToken } from "@/lib/api";

export type QueueItem = {
  client_id: string;
  kind: "sample" | "traits" | "observation";
  payload: any;
  photo?: Blob | null;
  title: string;
  created_at: string;
  status: "pending" | "failed" | "sent";
  error?: string;
  result?: any;
};

const DB = "sentinya-terrain";
const STORE = "queue";

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "client_id" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const r = fn(t.objectStore(STORE));
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}

export const queue = {
  put: (item: QueueItem) => tx("readwrite", (s) => s.put(item)),
  remove: (id: string) => tx("readwrite", (s) => s.delete(id)),
  all: async () => ((await tx<QueueItem[]>("readonly", (s) => s.getAll())) || []).sort((a, b) => a.created_at.localeCompare(b.created_at)),
};

export function newClientId() {
  const rnd = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(36).slice(2) + Date.now().toString(36);
  return `mob-${rnd.slice(0, 24)}`;
}

async function post(path: string, init: RequestInit) {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}/api${path}`, { ...init, headers });
  let data: any = null;
  try { data = await res.json(); } catch {}
  return { res, data };
}

/** Envoie la file dans l'ordre. Réseau absent : on s'arrête et on réessaiera ; refus de l'API : l'envoi est marqué en échec. */
export async function syncQueue(onProgress?: () => void): Promise<{ sent: number; failed: number; offline: boolean }> {
  let sent = 0, failed = 0;
  for (const item of await queue.all()) {
    if (item.status === "sent") continue;
    try {
      let result = item.result;
      if (!result) {
        const { res, data } = await post("/field/submissions", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ client_id: item.client_id, kind: item.kind, captured_at: item.created_at, [item.kind]: item.payload }),
        });
        if (res.status === 401) return { sent, failed, offline: false };
        if (!res.ok) {
          const detail = typeof data?.detail === "string" ? data.detail : Array.isArray(data?.detail) ? data.detail.map((d: any) => d.msg).join(" ; ") : `Erreur ${res.status}`;
          await queue.put({ ...item, status: "failed", error: detail });
          failed++; onProgress?.(); continue;
        }
        result = data;
        await queue.put({ ...item, result });
      }
      if (item.photo && item.kind === "sample" && result?.entity_id) {
        const form = new FormData();
        form.append("file", item.photo, "photo.jpg");
        const { res } = await post(`/field/samples/${result.entity_id}/photo`, { method: "POST", body: form });
        if (!res.ok && res.status !== 409) {
          await queue.put({ ...item, result, status: "failed", error: `Photo refusée (${res.status})` });
          failed++; onProgress?.(); continue;
        }
      }
      await queue.remove(item.client_id);
      sent++; onProgress?.();
    } catch {
      return { sent, failed, offline: true };
    }
  }
  return { sent, failed, offline: false };
}

/** Réduit une photo à 1600 px et la recompresse en JPEG pour économiser la connexion du terrain. */
export async function shrinkPhoto(file: File, max = 1600): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d")!.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    return await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b || file), "image/jpeg", 0.82));
  } catch {
    return file;
  }
}

const BOOT_KEY = "sentinya_field_boot";
export function cachedBoot(): any | null {
  try { return JSON.parse(localStorage.getItem(BOOT_KEY) || "null"); } catch { return null; }
}
export function storeBoot(b: any) {
  try { localStorage.setItem(BOOT_KEY, JSON.stringify(b)); } catch {}
}
