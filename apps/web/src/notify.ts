export interface UserSettings {
  broker: { number: number; name: string; tms_url: string | null } | null;
  notify_browser: boolean; notify_kinds: string[] | null;
  quiet_start: number | null; quiet_end: number | null; email: string | null;
}

/** Fired after settings are saved, so the header and the notifier use them at once. */
export const SETTINGS_EVENT = "hub:settings";

/** Quiet hours may cross midnight (22 → 6). The end hour is not quiet; equal hours mean none. */
export function inQuietHours(hour: number, start: number | null, end: number | null): boolean {
  if (start == null || end == null || start === end) return false;
  return start < end ? hour >= start && hour < end : hour >= start || hour < end;
}

export interface NewAlert { id: number; kind: string; message: string; read: boolean }

/** Unread alerts newer than the last one shown, oldest first, limited to the chosen types. */
export function alertsToShow(events: NewAlert[], lastId: number, kinds: string[] | null): NewAlert[] {
  return events.filter((e) => e.id > lastId && !e.read && (!kinds || kinds.includes(e.kind))).sort((a, b) => a.id - b.id);
}

export async function showNotification(title: string, body: string) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const options = { body, icon: "/icon.svg", tag: "nepse-alpha-alerts", data: { url: "/alerts" } };
  // Android only allows notifications through the service worker.
  const worker = await navigator.serviceWorker?.getRegistration().catch(() => undefined);
  if (worker) await worker.showNotification(title, options);
  else new Notification(title, options);
}
