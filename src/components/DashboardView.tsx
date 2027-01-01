"use client";

import React, { useState } from "react";
import { Plus } from "lucide-react";
import { BillRadarItem, FamilyMember } from "@/lib/api";
import { toPaise, formatPaise, rupees } from "@/lib/money";
import SafeVerifyPaymentModal from "@/components/SafeVerifyPaymentModal";

interface DashboardViewProps {
  currentMode: "individual" | "family";
  upcomingBills: BillRadarItem[];
  allBills: BillRadarItem[];
  onOpenAddRadar: () => void;
  onOpenUPIIntentModal: (bill: BillRadarItem) => void;
  onRefreshDashboard: () => void;
  familyId?: string;
  /** Set when a name is picked: show only the bills that member paid. */
  paidBy?: FamilyMember | null;
  canPayOnline: boolean;
  canMarkPaid: boolean;
  payers?: FamilyMember[];
}

/**
 * Paid and unpaid totals: for the current calendar month and for all bills.
 * "This month" goes by the due date, or by the payment date for one member's payments.
 */
function billTotals(bills: BillRadarItem[], byPaymentDate: boolean) {
  const monthOf = (d: Date) => `${d.getFullYear()}-${d.getMonth()}`;
  const thisMonth = monthOf(new Date());
  const month = { paid: 0, due: 0 };
  const all = { paid: 0, due: 0 };
  for (const bill of bills) {
    const key = bill.is_paid ? "paid" : "due";
    const paise = toPaise(bill.amount);
    all[key] += paise;
    // A due date has no time, so read it as local midnight.
    const date =
      byPaymentDate && bill.paid_at
        ? new Date(bill.paid_at)
        : new Date(`${bill.due_date}T00:00:00`);
    if (monthOf(date) === thisMonth) month[key] += paise;
  }
  return { month, all };
}

/** `showPayer` is on for family bills, where it matters who paid. */
function StatusLabel({
  bill,
  showPayer,
}: {
  bill: BillRadarItem;
  showPayer: boolean;
}) {
  if (bill.is_paid) {
    const offline = bill.bill_status === "PAID_UNVERIFIED";
    // The server tags offline payer names; the label says "offline" itself.
    const name = bill.paid_by_display_name?.replace(" (Self-Reported)", "");
    const text =
      showPayer && name
        ? `Paid by ${name} · ${offline ? "offline" : "online"}`
        : offline
          ? "Marked paid"
          : "Paid";
    return (
      <span className={offline ? "text-gray-500" : "text-emerald-700"}>
        {text}
      </span>
    );
  }
  if (bill.bill_status === "OVERDUE")
    return <span className="text-rose-600 font-medium">Overdue</span>;
  return <span className="text-gray-500">Due {bill.due_date}</span>;
}

export default function DashboardView({
  currentMode,
  upcomingBills,
  allBills,
  onOpenAddRadar,
  onOpenUPIIntentModal,
  onRefreshDashboard,
  familyId,
  paidBy,
  canPayOnline,
  canMarkPaid,
  payers,
}: DashboardViewProps) {
  const [filter, setFilter] = useState<"soon" | "all">("soon");
  const [verifyModalBill, setVerifyModalBill] = useState<BillRadarItem | null>(
    null,
  );

  const paidByMember = paidBy
    ? allBills.filter((b) => b.is_paid && b.paid_by_user_id === paidBy.user_id)
    : null;
  const bills = paidByMember ?? (filter === "soon" ? upcomingBills : allBills);
  const totals = billTotals(paidByMember ?? allBills, Boolean(paidByMember));

  return (
    <div className="space-y-4 px-4 pt-4 pb-24">
      <div className="grid grid-cols-2 gap-3">
        {(
          [
            ["This month", totals.month, "month-summary"],
            ["All time", totals.all, "total-summary"],
          ] as const
        ).map(([label, sum, testId]) => (
          <div
            key={testId}
            data-testid={testId}
            className="p-3 rounded-2xl border border-gray-100 shadow-sm"
          >
            <div className="text-xs text-gray-500">{label}</div>
            <div className="font-semibold text-emerald-700">
              ₹{formatPaise(sum.paid)} paid
            </div>
            {!paidByMember && (
              <div className="text-sm text-gray-900">
                ₹{formatPaise(sum.due)} due
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">
          {paidBy
            ? `Paid by ${paidBy.display_name}`
            : currentMode === "family"
              ? "Family bills"
              : "Bills due"}
        </h2>
        <button
          onClick={onOpenAddRadar}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition"
        >
          <Plus className="w-4 h-4" />
          Add bill
        </button>
      </div>

      {!paidBy && (
      <div className="inline-flex p-1 bg-gray-100 rounded-lg text-sm">
        {(
          [
            ["soon", "Next 7 days"],
            ["all", "All"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setFilter(key)}
            className={`px-3 py-1 rounded-md transition ${
              filter === key
                ? "bg-white text-gray-900 shadow-sm"
                : "text-gray-500 hover:text-gray-800"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      )}

      {bills.length === 0 ? (
        <div className="py-10 text-center text-sm text-gray-500 rounded-2xl border border-dashed border-gray-200">
          {paidBy
            ? `${paidBy.display_name} has not paid a family bill yet`
            : filter === "soon"
              ? "Nothing due this week"
              : "No bills yet"}
        </div>
      ) : (
        <ul className="space-y-2 lg:space-y-0 lg:grid lg:grid-cols-2 lg:gap-3">
          {bills.map((bill) => (
            <li
              key={bill.id}
              className="p-4 rounded-2xl bg-white border border-gray-100 shadow-sm"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-medium truncate">{bill.title}</div>
                  <div className="text-sm mt-0.5">
                    <StatusLabel
                      bill={bill}
                      showPayer={currentMode === "family"}
                    />
                  </div>
                </div>
                <div className="text-base font-semibold shrink-0">
                  {rupees(bill.amount)}
                </div>
              </div>

              {!bill.is_paid && (
                <div className="flex gap-2 mt-3">
                  {canPayOnline && (
                    <button
                      onClick={() => onOpenUPIIntentModal(bill)}
                      className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition"
                    >
                      Pay with UPI
                    </button>
                  )}
                  {canMarkPaid && (
                    <button
                      onClick={() => setVerifyModalBill(bill)}
                      className="flex-1 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 rounded-xl text-sm font-medium transition"
                    >
                      Mark paid
                    </button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      <SafeVerifyPaymentModal
        key={verifyModalBill?.id ?? "none"}
        payers={payers}
        isOpen={Boolean(verifyModalBill)}
        onClose={() => setVerifyModalBill(null)}
        bill={verifyModalBill}
        currentMode={currentMode}
        familyId={familyId}
        onSuccess={onRefreshDashboard}
      />
    </div>
  );
}
