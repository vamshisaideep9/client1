type Topic = "leads" | "notifications";
type Refresh = () => void | Promise<void>;

const listeners: Record<Topic, Set<Refresh>> = {
  leads: new Set(),
  notifications: new Set(),
};
let timer: number | undefined;
let channel: BroadcastChannel | undefined;
const channelName = "dhanadhara-workspace-updates";

function openChannel(): BroadcastChannel | undefined {
  try {
    return typeof BroadcastChannel === "undefined" ? undefined : new BroadcastChannel(channelName);
  } catch {
    // Browser storage policies can disable cross-tab messaging.
    return undefined;
  }
}

function notify(topic: Topic) {
  if (document.hidden || !navigator.onLine) return;
  for (const refresh of listeners[topic]) void refresh();
}

function refreshVisible() {
  notify("leads");
  notify("notifications");
}

export function observeWorkspaceUpdates(topic: Topic, refresh: Refresh): () => void {
  if (!listeners.leads.size && !listeners.notifications.size) {
    timer = window.setInterval(refreshVisible, 1000);
    document.addEventListener("visibilitychange", refreshVisible);
    window.addEventListener("online", refreshVisible);
    window.addEventListener("pageshow", refreshVisible);
    channel = openChannel();
    if (channel) {
      channel.onmessage = ({ data }) => {
        if (data === "leads" || data === "notifications") notify(data);
      };
    }
  }
  listeners[topic].add(refresh);
  return () => {
    listeners[topic].delete(refresh);
    if (listeners.leads.size || listeners.notifications.size) return;
    window.clearInterval(timer);
    document.removeEventListener("visibilitychange", refreshVisible);
    window.removeEventListener("online", refreshVisible);
    window.removeEventListener("pageshow", refreshVisible);
    channel?.close();
    channel = undefined;
  };
}

/** Only a topic name crosses tabs. All data is fetched with the receiving session. */
export function notifyWorkspaceWrite(path: string) {
  if (typeof window === "undefined") return;
  const notifications = path.startsWith("/api/v1/notifications/");
  const leads = /\/(?:leads?|lead-details|applications|loan-applications|tasks|property-deals|referrals|teams|site-visits|enquiries|relationships|relationship-manager)(?:[/?]|$)/.test(path);
  if (!notifications && !leads) return;
  const sender = channel ?? openChannel();
  for (const topic of (leads ? ["leads", "notifications"] : ["notifications"]) as Topic[]) {
    notify(topic);
    try {
      sender?.postMessage(topic);
    } catch {
      // Other tabs also check the API with their foreground timer.
    }
  }
  if (sender !== channel) sender?.close();
}
