"use client";

import React, { useState } from "react";
import { Plus } from "lucide-react";
import { BillRadarItem } from "@/lib/api";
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
}

/** Paid and unpaid totals for bills due in the current calendar month. */
function monthTotals(bills: BillRadarItem[], today = new Date()) {
  // Local calendar month, "YYYY-MM"
  const month = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`;
  let paid = 0;
  let due = 0;
  for (const bill of bills) {
    if (!bill.due_date.startsWith(month)) continue;
    if (bill.is_paid) paid += toPaise(bill.amount);
    else due += toPaise(bill.amount);
  }
  return { paid: formatPaise(paid), due: formatPaise(due) };
}

function StatusLabel({ bill }: { bill: BillRadarItem }) {
  if (bill.bill_status === "PAID")
    return <span className="text-emerald-700">Paid</span>;
  if (bill.bill_status === "PAID_UNVERIFIED")
    return (
      <span className="text-gray-500">
        Marked paid
        {bill.paid_by_display_name ? ` by ${bill.paid_by_display_name}` : ""}
      </span>
    );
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
}: DashboardViewProps) {
  const [filter, setFilter] = useState<"soon" | "all">("soon");
  const [verifyModalBill, setVerifyModalBill] = useState<BillRadarItem | null>(
    null,
  );

  const bills = filter === "soon" ? upcomingBills : allBills;
  const totals = monthTotals(allBills);

  return (
    <div className="space-y-4 px-4 pt-4 pb-24">
      <p className="text-sm text-gray-600" data-testid="month-summary">
        This month:{" "}
        <span className="font-semibold text-emerald-700">
          ₹{totals.paid} paid
        </span>
        , <span className="font-semibold text-gray-900">₹{totals.due} due</span>
      </p>

      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">
          {currentMode === "family" ? "Family bills" : "Bills due"}
        </h2>
        <button
          onClick={onOpenAddRadar}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition"
        >
          <Plus className="w-4 h-4" />
          Add bill
        </button>
      </div>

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

      {bills.length === 0 ? (
        <div className="py-10 text-center text-sm text-gray-500 rounded-2xl border border-dashed border-gray-200">
          {filter === "soon" ? "Nothing due this week" : "No bills yet"}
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
                    <StatusLabel bill={bill} />
                  </div>
                </div>
                <div className="text-base font-semibold shrink-0">
                  {rupees(bill.amount)}
                </div>
              </div>

              {!bill.is_paid && (
                <div className="flex gap-2 mt-3">
                  <button
                    onClick={() => onOpenUPIIntentModal(bill)}
                    className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition"
                  >
                    Pay with UPI
                  </button>
                  <button
                    onClick={() => setVerifyModalBill(bill)}
                    className="flex-1 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 rounded-xl text-sm font-medium transition"
                  >
                    Mark paid
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      <SafeVerifyPaymentModal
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
