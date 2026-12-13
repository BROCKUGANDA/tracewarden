"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/data/page-header";
import { SourceLabel } from "@/components/data/source-label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { NOTIFICATION_SETTINGS, type NotificationPreferenceItem } from "@/lib/api";
import { demoDataAllowed, metricSource, probeApi, sourceFor, type ApiStatus } from "@/lib/api-source";

export default function NotificationsPage() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>();
  const [items, setItems] = useState<NotificationPreferenceItem[]>([]);
  const [recipientEmail, setRecipientEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [savingEvent, setSavingEvent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const loadPreferences = async () => {
      const status = await probeApi();
      if (cancelled) return;
      setApiStatus(status);
      try {
        const adapter = sourceFor(status);
        if (!adapter) {
          if (!cancelled) setError("Notification preferences are unavailable: no API session.");
          return;
        }
        const preferences = await adapter.getNotificationPreferences();
        if (!cancelled) {
          setItems(preferences.items);
          if (status.source === "live") setRecipientEmail(preferences.recipient_email);
        }
      } catch {
        if (!cancelled) setError("Notification preferences could not be loaded from the API.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void loadPreferences();
    return () => {
      cancelled = true;
    };
  }, []);

  const updatePreference = async (eventType: string, enabled: boolean) => {
    if (apiStatus?.source !== "live" || savingEvent !== null) return;
    setSavingEvent(eventType);
    setError(null);
    const previous = items.find((item) => item.event_type === eventType)?.email_enabled ?? false;
    setItems((current) =>
      current.map((item) =>
        item.event_type === eventType ? { ...item, email_enabled: enabled } : item,
      ),
    );
    try {
      const adapter = sourceFor(apiStatus);
      if (!adapter) throw new Error("No permitted data source for this session");
      const saved = await adapter.updateNotificationPreference(eventType, enabled);
      setItems((current) =>
        current.map((item) => (item.event_type === eventType ? saved : item)),
      );
    } catch {
      setItems((current) =>
        current.map((item) =>
          item.event_type === eventType ? { ...item, email_enabled: previous } : item,
        ),
      );
      setError("Your preference could not be saved. Please try again.");
    } finally {
      setSavingEvent(null);
    }
  };

  const live = apiStatus?.source === "live";
  const demo = demoDataAllowed(apiStatus);
  const source = metricSource(apiStatus, "/api/v1/notifications/preferences");

  return (
    <div>
      <PageHeader eyebrow="Settings" title="Notifications" description="Choose which TRACEWARDEN events reach your account email." />
      <div className="mb-3">
        <SourceLabel source={source} />
      </div>
      <Card className="max-w-3xl">
        <CardHeader>
          <CardTitle>Event notifications</CardTitle>
          <CardDescription>
            {live && recipientEmail
              ? `Delivered to ${recipientEmail}. Security and billing alerts are always on.`
              : demo
                ? "Demo workspace: preferences are simulated and cannot be saved."
                : "Notification preferences are unavailable while the API is unreachable."}
          </CardDescription>
        </CardHeader>
        <CardContent className="divide-y divide-[color:var(--wc-border)] p-0">
          {loading && <p className="px-4 py-3 text-[12px] text-muted">Loading preferences…</p>}
          {!loading && items.map((item) => (
            <div key={item.event_type} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <label htmlFor={`n-${item.event_type}`} className="text-[12.5px] font-medium">
                  {item.label}{item.mandatory ? " · Required" : ""}
                </label>
                <p className="text-[11px] text-muted">
                  {item.description} · via email
                </p>
              </div>
              <Switch
                id={`n-${item.event_type}`}
                checked={item.email_enabled}
                disabled={!live || item.mandatory || savingEvent !== null}
                onCheckedChange={(enabled) => void updatePreference(item.event_type, enabled)}
                aria-label={`Toggle ${item.label}`}
              />
            </div>
          ))}
          {!loading && items.length === 0 && !error && (
            <p className="px-4 py-3 text-[12px] text-muted">
              {NOTIFICATION_SETTINGS.length} notification categories are available when connected.
            </p>
          )}
        </CardContent>
      </Card>
      {error && <p className="mt-3 text-[12px] text-danger" role="alert">{error}</p>}
    </div>
  );
}
