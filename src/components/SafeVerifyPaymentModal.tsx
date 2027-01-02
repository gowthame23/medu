"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import {
  api,
  BillRadarItem,
  FamilyMember,
  MarkPaidCovers,
} from "@/lib/api";
import { parsePositiveRupees, rupees } from "@/lib/money";
import { inputClass, labelClass, errorBox } from "@/components/formStyles";
import Sheet from "@/components/Sheet";
import PayerPicker from "@/components/PayerPicker";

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

function defaultCoversForBill(interval?: string): MarkPaidCovers {
  if (interval === "MONTHLY") return "MONTHLY";
  if (interval === "QUARTERLY") return "QUARTERLY";
  if (interval === "YEARLY") return "YEARLY";
  return "ONCE";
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
  const [amountInput, setAmountInput] = useState(() => bill?.amount ?? "");
  const [covers, setCovers] = useState<MarkPaidCovers>(() =>
    defaultCoversForBill(bill?.recurrence_interval),
  );
  const [useCustomDate, setUseCustomDate] = useState(false);
  const [customNextDate, setCustomNextDate] = useState("");
  const [paidBy, setPaidBy] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen || !bill) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      const normalizedAmount = parsePositiveRupees(amountInput);

      let nextDueDate: string | undefined;
      if (covers !== "ONCE" && useCustomDate) {
        if (!customNextDate) {
          throw new Error("Pick the next due date.");
        }
        if (customNextDate <= bill.due_date) {
          throw new Error("Next due date must be after the current due date.");
        }
        nextDueDate = customNextDate;
      }

      const payload = {
        amount: normalizedAmount,
        covers,
        ...(nextDueDate ? { next_due_date: nextDueDate } : {}),
      };

      if (currentMode === "family" && familyId) {
        await api.families.markBillPaid(familyId, bill.id, {
          ...payload,
          ...(payers ? { paid_by_user_id: paidBy ?? undefined } : {}),
        });
      } else {
        await api.bills.markPersonalPaid(bill.id, payload);
      }

      onSuccess();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not record payment.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Sheet title="Did you pay?" onClose={onClose}>
      <div className="flex items-center justify-between p-3 rounded-xl bg-gray-50">
        <span className="font-medium">{bill.title}</span>
        <span className="font-semibold">{rupees(bill.amount)}</span>
      </div>

      <p className="text-sm text-gray-600">
        {bill.amount_varies
          ? "Amount changes each time — enter what you paid."
          : `Same ${rupees(bill.amount)}, or changed?`}
      </p>

      <form onSubmit={handleSubmit} className="space-y-3">
        <label className={labelClass}>
          Amount paid (₹)
          <input
            type="number"
            step="0.01"
            min="0.01"
            required
            value={amountInput}
            onChange={(e) => setAmountInput(e.target.value)}
            className={inputClass}
          />
        </label>

        <label className={labelClass}>
          Covers
          <select
            value={covers}
            onChange={(e) => {
              const next = e.target.value as MarkPaidCovers;
              setCovers(next);
              if (next === "ONCE") {
                setUseCustomDate(false);
                setCustomNextDate("");
              }
            }}
            className={inputClass}
          >
            <option value="ONCE">
              {bill.recurrence_interval === "NONE"
                ? "Just once"
                : "Don't repeat again"}
            </option>
            <option value="MONTHLY">1 month</option>
            <option value="QUARTERLY">3 months</option>
            <option value="YEARLY">1 year</option>
          </select>
        </label>

        {covers !== "ONCE" && (
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm text-gray-700 select-none">
              <input
                type="checkbox"
                checked={useCustomDate}
                onChange={(e) => setUseCustomDate(e.target.checked)}
                className="h-4 w-4 rounded border-gray-300 text-emerald-600 focus:ring-emerald-600"
              />
              Pick a custom next due date
            </label>
            {useCustomDate && (
              <label className={labelClass}>
                Next due date
                <input
                  type="date"
                  required
                  value={customNextDate}
                  onChange={(e) => setCustomNextDate(e.target.value)}
                  className={inputClass}
                />
              </label>
            )}
          </div>
        )}

        {payers && (
          <PayerPicker
            label="Who paid?"
            payers={payers}
            selected={paidBy}
            onSelect={setPaidBy}
          />
        )}

        {error && <div className={errorBox}>{error}</div>}

        <div className="flex gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="flex-1 py-3 rounded-xl border border-gray-200 text-sm font-medium text-gray-700 hover:bg-gray-50 transition disabled:opacity-50"
          >
            Not yet
          </button>
          <button
            type="submit"
            disabled={isSubmitting || (Boolean(payers) && !paidBy)}
            className="flex-1 py-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
            Yes, I paid
          </button>
        </div>
      </form>
    </Sheet>
  );
}
