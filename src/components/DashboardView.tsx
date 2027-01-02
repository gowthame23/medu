"use client";

import React, { useState } from "react";
import { ExternalLink, FileImage, Pencil, Plus, Trash2 } from "lucide-react";
import { api, BillRadarItem, FamilyMember } from "@/lib/api";
import { toPaise, formatPaise, rupees } from "@/lib/money";
import AddRadarModal from "@/components/AddRadarModal";
import { normalizeHttpsUrl } from "@/lib/services";
import SafeVerifyPaymentModal from "@/components/SafeVerifyPaymentModal";
import ReceiptProofSheet from "@/components/ReceiptProofSheet";

interface DashboardViewProps {
  currentMode: "individual" | "family";
  upcomingBills: BillRadarItem[];
  allBills: BillRadarItem[];
  onOpenAddRadar: () => void;
  onRefreshDashboard: () => void;
  familyId?: string;
  canMarkPaid: boolean;
  canDelete?: boolean;
  payers?: FamilyMember[];
  isDemoAccount?: boolean;
  hasLoadError?: boolean;
}

/**
 * Paid and unpaid totals, for bills due in the current calendar month and for
 * all bills.
 */
function billTotals(bills: BillRadarItem[]) {
  const monthOf = (d: Date) => `${d.getFullYear()}-${d.getMonth()}`;
  const thisMonth = monthOf(new Date());
  const month = { paid: 0, due: 0 };
  const all = { paid: 0, due: 0 };
  for (const bill of bills) {
    const key = bill.is_paid ? "paid" : "due";
    const paise = toPaise(bill.amount);
    all[key] += paise;
    // A due date has no time, so read it as local midnight.
    if (monthOf(new Date(`${bill.due_date}T00:00:00`)) === thisMonth)
      month[key] += paise;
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
        {bill.proof_reference ? ` · Ref: ${bill.proof_reference}` : ""}
      </span>
    );
  }
  if (bill.bill_status === "OVERDUE") {
    return (
      <span className="text-rose-600 font-medium">
        Overdue{bill.amount_varies ? " · amount changes" : ""}
      </span>
    );
  }
  return (
    <span className="text-gray-500">
      Due {bill.due_date}
      {bill.amount_varies ? " · amount changes" : ""}
    </span>
  );
}

export default function DashboardView({
  currentMode,
  upcomingBills,
  allBills,
  onOpenAddRadar,
  onRefreshDashboard,
  familyId,
  canMarkPaid,
  canDelete = false,
  payers,
  isDemoAccount = false,
  hasLoadError = false,
}: DashboardViewProps) {
  const [filter, setFilter] = useState<"soon" | "all">("soon");
  const [verifyModalBill, setVerifyModalBill] = useState<BillRadarItem | null>(
    null,
  );
  const [proofSheetBill, setProofSheetBill] = useState<BillRadarItem | null>(
    null,
  );
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [editingBill, setEditingBill] = useState<BillRadarItem | null>(null);

  const handleDeleteBill = async (bill: BillRadarItem) => {
    if (bill.is_paid || !canDelete) return;
    if (!confirm(`Delete "${bill.title}"?`)) return;
    setDeletingId(bill.id);
    setDeleteError(null);
    try {
      if (currentMode === "family" && familyId) {
        await api.families.deleteBill(familyId, bill.id);
      } else {
        await api.bills.deletePersonal(bill.id);
      }
      onRefreshDashboard();
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Could not delete the bill.",
      );
    } finally {
      setDeletingId(null);
    }
  };

  const bills = filter === "soon" ? upcomingBills : allBills;
  const totals = billTotals(allBills);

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
            <div className="text-sm text-gray-900">
              ₹{formatPaise(sum.due)} due
            </div>
          </div>
        ))}
      </div>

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

      {deleteError && (
        <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-xl">
          {deleteError}
        </div>
      )}

      {bills.length === 0 ? (
        hasLoadError ? null : (
          <div className="py-10 text-center text-sm text-gray-500 rounded-2xl border border-dashed border-gray-200">
            {filter === "soon" ? "Nothing due this week" : "No bills yet"}
          </div>
        )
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
                <div className="flex items-center gap-1 shrink-0">
                  <div className="text-base font-semibold">
                    {rupees(bill.amount)}
                  </div>
                  {!bill.is_paid && canDelete && (
                    <button
                      type="button"
                      onClick={() => setEditingBill(bill)}
                      title="Edit bill"
                      aria-label={`Edit ${bill.title}`}
                      className="p-1 text-gray-300 hover:text-emerald-600 transition"
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                  )}
                  {!bill.is_paid && canDelete && (
                    <button
                      type="button"
                      onClick={() => handleDeleteBill(bill)}
                      disabled={deletingId === bill.id}
                      title="Delete bill"
                      aria-label={`Delete ${bill.title}`}
                      className="p-1.5 text-gray-300 hover:text-rose-600 rounded-lg transition disabled:opacity-40"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>

              {!bill.is_paid && canMarkPaid && (() => {
                const safeUrl = normalizeHttpsUrl(bill.website_url);
                return (
                  <div className="flex gap-2 mt-3">
                    {safeUrl ? (
                      <a
                        href={safeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={() => setVerifyModalBill(bill)}
                        className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition inline-flex items-center justify-center gap-1.5"
                      >
                        Pay
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setVerifyModalBill(bill)}
                        className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition"
                      >
                        I paid
                      </button>
                    )}
                    </div>
                  );
                })()}
              {bill.is_paid && (bill.has_proof || !isDemoAccount) && (
                <div className="mt-2">
                  <button
                    type="button"
                    onClick={() => setProofSheetBill(bill)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700 hover:underline"
                  >
                    <FileImage className="w-3.5 h-3.5" />
                    {bill.has_proof ? "View receipt" : "Attach receipt"}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {editingBill && (
        <AddRadarModal
          key={editingBill.id}
          isOpen
          editBill={editingBill}
          onClose={() => setEditingBill(null)}
          onSuccess={onRefreshDashboard}
          currentMode={currentMode}
          familyId={familyId}
        />
      )}

      <SafeVerifyPaymentModal
        key={verifyModalBill?.id ?? "none"}
        payers={payers}
        isDemoAccount={isDemoAccount}
        isOpen={Boolean(verifyModalBill)}
        onClose={() => setVerifyModalBill(null)}
        bill={verifyModalBill}
        currentMode={currentMode}
        familyId={familyId}
        onSuccess={onRefreshDashboard}
      />

      <ReceiptProofSheet
        key={proofSheetBill?.id ?? "none"}
        bill={proofSheetBill}
        isDemoAccount={isDemoAccount}
        onClose={() => setProofSheetBill(null)}
        onUploaded={onRefreshDashboard}
      />
    </div>
  );
}
