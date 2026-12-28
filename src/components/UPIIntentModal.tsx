"use client";

import React, { useState } from "react";
import { Loader2, CheckCircle2 } from "lucide-react";
import { api, BillRadarItem } from "@/lib/api";
import { rupees } from "@/lib/money";
import Sheet from "@/components/Sheet";

interface UPIIntentModalProps {
  bill: BillRadarItem | null;
  isOpen: boolean;
  onClose: () => void;
  onPaymentReconciled: () => void;
  currentMode: "individual" | "family";
  familyId?: string;
}

/**
 * Render with key={bill.id}: the idempotency key is made once per mount, so a
 * double tap on the same bill is one payment, and a new bill gets a new key.
 */
export default function UPIIntentModal({
  bill,
  isOpen,
  onClose,
  onPaymentReconciled,
  currentMode,
  familyId,
}: UPIIntentModalProps) {
  const [isPaying, setIsPaying] = useState<boolean>(false);
  const [paymentRef, setPaymentRef] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [idempotencyKey] = useState<string>(() => crypto.randomUUID());

  if (!isOpen || !bill) return null;

  const handlePay = async () => {
    setIsPaying(true);
    setError(null);
    try {
      const result =
        currentMode === "family" && familyId
          ? await api.families.payBill(familyId, bill.id, idempotencyKey)
          : await api.bills.payPersonal(bill.id, idempotencyKey);
      setPaymentRef(result.payment_reference);
      setTimeout(() => {
        onPaymentReconciled();
        onClose();
      }, 1500);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Payment failed. Try again.",
      );
      setIsPaying(false);
    }
  };

  return (
    <Sheet title="Pay with UPI" onClose={onClose}>
      <div className="flex items-center justify-between p-3 rounded-xl bg-emerald-50">
        <div>
          <div className="font-medium">{bill.title}</div>
          <div className="text-sm text-gray-500">Due {bill.due_date}</div>
        </div>
        <div className="text-xl font-semibold text-emerald-800">
          {rupees(bill.amount)}
        </div>
      </div>

      {error && (
        <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-xl">
          {error}
        </div>
      )}

      {paymentRef ? (
        <div className="py-4 text-center space-y-1">
          <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
          <div className="font-semibold">Paid</div>
          <div className="text-xs text-gray-500">Ref {paymentRef}</div>
        </div>
      ) : (
        <>
          <p className="text-xs text-gray-500">
            Demo only: no real money moves.
          </p>
          <button
            onClick={handlePay}
            disabled={isPaying}
            className="w-full flex items-center justify-center gap-2 py-3 bg-emerald-600 hover:bg-emerald-700 text-white font-medium rounded-xl transition disabled:opacity-50 text-sm"
          >
            {isPaying && <Loader2 className="w-4 h-4 animate-spin" />}
            Pay {rupees(bill.amount)}
          </button>
        </>
      )}
    </Sheet>
  );
}
