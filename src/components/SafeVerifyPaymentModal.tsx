"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { api, BillRadarItem, FamilyMember } from "@/lib/api";
import { rupees } from "@/lib/money";
import Sheet from "@/components/Sheet";

interface SafeVerifyPaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
  bill: BillRadarItem | null;
  currentMode: "individual" | "family";
  familyId?: string;
  /** Family login only: the members to choose from as the one who paid. */
  payers?: FamilyMember[];
  onSuccess: () => void;
}

export default function SafeVerifyPaymentModal({
  isOpen,
  onClose,
  bill,
  currentMode,
  familyId,
  payers,
  onSuccess,
}: SafeVerifyPaymentModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paidBy, setPaidBy] = useState<string | null>(null);

  if (!isOpen || !bill) return null;

  const handleMarkPaid = async () => {
    setIsSubmitting(true);
    setError(null);
    try {
      if (currentMode === "family" && familyId) {
        await api.families.markBillPaid(familyId, bill.id, paidBy ?? undefined);
      } else {
        await api.bills.markPersonalPaid(bill.id);
      }
      onSuccess();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not mark as paid.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Sheet title={payers ? "Who paid?" : "Already paid?"} onClose={onClose}>
      <div className="flex items-center justify-between p-3 rounded-xl bg-gray-50">
        <span className="font-medium">{bill.title}</span>
        <span className="font-semibold">{rupees(bill.amount)}</span>
      </div>

      {payers ? (
        <div className="space-y-2">
          <p className="text-sm text-gray-600">
            Pick the person who paid this outside Mend.
          </p>
          <div className="grid grid-cols-2 gap-2">
            {payers.map((p) => (
              <button
                key={p.user_id}
                type="button"
                aria-pressed={paidBy === p.user_id}
                onClick={() => setPaidBy(p.user_id)}
                className={`py-2.5 rounded-xl text-sm font-medium transition ${
                  paidBy === p.user_id
                    ? "bg-emerald-600 text-white"
                    : "bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                }`}
              >
                {p.display_name}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="text-sm text-gray-600">
          Use this if you paid somewhere else. Your family will see your name on
          it.
        </p>
      )}

      {error && (
        <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-xl">
          {error}
        </div>
      )}

      <button
        onClick={handleMarkPaid}
        disabled={isSubmitting || (Boolean(payers) && !paidBy)}
        className="w-full py-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition flex items-center justify-center gap-2 disabled:opacity-50"
      >
        {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
        Yes, mark as paid
      </button>
    </Sheet>
  );
}
