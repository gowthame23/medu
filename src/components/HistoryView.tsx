"use client";

import React from "react";
import { BillRadarItem } from "@/lib/api";
import { toPaise, formatPaise, rupees } from "@/lib/money";

interface HistoryViewProps {
  title: string;
  note: string;
  /** Paid bills of one person. */
  payments: BillRadarItem[];
}

const monthLabel = (d: Date) =>
  d.toLocaleDateString("en-IN", { month: "long", year: "numeric" });

const total = (bills: BillRadarItem[]) =>
  formatPaise(bills.reduce((sum, b) => sum + toPaise(b.amount), 0));

/** One person's payments: total, this month, and every month's payments. */
export default function HistoryView({
  title,
  note,
  payments,
}: HistoryViewProps) {
  // Newest first, then grouped by the month the payment was made.
  const sorted = payments
    .filter((b) => b.paid_at)
    .sort((a, b) => Date.parse(b.paid_at!) - Date.parse(a.paid_at!));
  const months = new Map<string, BillRadarItem[]>();
  for (const bill of sorted) {
    const month = monthLabel(new Date(bill.paid_at!));
    months.set(month, [...(months.get(month) ?? []), bill]);
  }
  const thisMonth = months.get(monthLabel(new Date())) ?? [];

  return (
    <div className="space-y-4 px-4 pt-4 pb-24">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="text-xs text-gray-500">{note}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {(
          [
            ["Paid this month", thisMonth, "month-summary"],
            ["Paid in total", sorted, "total-summary"],
          ] as const
        ).map(([label, bills, testId]) => (
          <div
            key={testId}
            data-testid={testId}
            className="p-3 rounded-2xl border border-gray-100 shadow-sm"
          >
            <div className="text-xs text-gray-500">{label}</div>
            <div className="text-lg font-semibold text-emerald-700">
              ₹{total(bills)}
            </div>
            <div className="text-xs text-gray-500">
              {bills.length} payment{bills.length === 1 ? "" : "s"}
            </div>
          </div>
        ))}
      </div>

      {sorted.length === 0 && (
        <div className="py-10 text-center text-sm text-gray-500 rounded-2xl border border-dashed border-gray-200">
          No payments yet
        </div>
      )}

      {[...months].map(([month, bills]) => (
        <section key={month} className="space-y-2">
          <div className="flex justify-between text-sm font-semibold">
            <h3>{month}</h3>
            <span>₹{total(bills)}</span>
          </div>
          <ul className="rounded-2xl border border-gray-100 shadow-sm divide-y divide-gray-100">
            {bills.map((bill) => (
              <li
                key={bill.id}
                className="p-3 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="font-medium truncate">{bill.title}</div>
                  <div className="text-xs text-gray-500">
                    {new Date(bill.paid_at!).toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "short",
                    })}
                    {" · "}
                    {bill.bill_status === "PAID_UNVERIFIED"
                      ? "offline"
                      : "online"}
                    {" · "}
                    {bill.family_group_id ? "family bill" : "private bill"}
                  </div>
                </div>
                <div className="font-semibold shrink-0">
                  {rupees(bill.amount)}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
