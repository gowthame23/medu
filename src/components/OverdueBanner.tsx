"use client";

import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api, NotificationItem } from "@/lib/api";

interface OverdueBannerProps {
  refreshTrigger: number;
}

/** Shows unread "bill overdue" alerts made by the overdue job. Dismiss marks one read. */
export default function OverdueBanner({ refreshTrigger }: OverdueBannerProps) {
  const [alerts, setAlerts] = useState<NotificationItem[]>([]);

  useEffect(() => {
    let active = true;
    api.notifications
      .list(20)
      .then((items) => {
        if (active)
          setAlerts(
            items.filter((n) => n.type === "BILL_OVERDUE" && !n.is_read),
          );
      })
      .catch(() => active && setAlerts([]));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  const dismiss = async (id: string) => {
    setAlerts((prev) => prev.filter((a) => a.id !== id));
    try {
      await api.notifications.markRead(id);
    } catch {
      // It shows again next time; nothing else to do.
    }
  };

  if (alerts.length === 0) return null;

  return (
    <div className="mx-4 mt-3 space-y-2" data-testid="overdue-banner">
      {alerts.slice(0, 3).map((a) => (
        <div
          key={a.id}
          className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-rose-50 border border-rose-100 text-sm text-rose-800"
        >
          <span>{a.message}</span>
          <button
            onClick={() => dismiss(a.id)}
            aria-label="Dismiss"
            className="p-1 rounded-lg hover:bg-rose-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      ))}
    </div>
  );
}
