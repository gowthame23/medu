"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import {
  api,
  BillRadarItem,
  FamilyMember,
  MarkPaidCovers,
} from "@/lib/api";
import { localToday } from "@/lib/dates";
import { parsePositiveRupees, rupees } from "@/lib/money";
import { parseReceiptText } from "@/lib/receipt";
import { inputClass, labelClass, errorBox } from "@/components/formStyles";
import Sheet from "@/components/Sheet";
import PayerPicker from "@/components/PayerPicker";
import { validateReceiptImageFile } from "@/components/ReceiptProofSheet";

interface SafeVerifyPaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
  bill: BillRadarItem | null;
  currentMode: "individual" | "family";
  familyId?: string;
  /** Family login only: the members to choose from as the one who paid. */
  payers?: FamilyMember[];
  isDemoAccount?: boolean;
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
  isDemoAccount = false,
  onSuccess,
}: SafeVerifyPaymentModalProps) {
  const [amountInput, setAmountInput] = useState(() => bill?.amount ?? "");
  const [covers, setCovers] = useState<MarkPaidCovers>(() =>
    defaultCoversForBill(bill?.recurrence_interval),
  );
  const [useCustomDate, setUseCustomDate] = useState(false);
  const [customNextDate, setCustomNextDate] = useState("");
  const [proofReference, setProofReference] = useState("");
  const [proofFile, setProofFile] = useState<File | null>(null);
  const [showPasteBox, setShowPasteBox] = useState(false);
  const [receiptText, setReceiptText] = useState("");
  const [receiptNote, setReceiptNote] = useState<string | null>(null);
  const [paidBy, setPaidBy] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [paidOn, setPaidOn] = useState("");
  const [paidTime, setPaidTime] = useState("");
  const [isReading, setIsReading] = useState(false);
  const [uploadFailed, setUploadFailed] = useState<string | null>(null);

  if (!isOpen || !bill) return null;

  const fillFromReceipt = (text: string) => {
    const parsed = parseReceiptText(text);
    const found: string[] = [];
    if (parsed.amount) {
      setAmountInput(parsed.amount);
      found.push(`amount ${rupees(parsed.amount)}`);
    }
    if (parsed.reference) {
      setProofReference(parsed.reference);
      found.push(`reference ${parsed.reference}`);
    }
    if (parsed.date && parsed.date <= localToday()) {
      setPaidOn(parsed.date);
      found.push(`date ${parsed.date}`);
    }
    if (parsed.time) {
      setPaidTime(parsed.time);
      found.push(`time ${parsed.time}`);
    }
    setReceiptNote(
      found.length > 0
        ? `Filled from receipt: ${found.join(" · ")}.`
        : "Could not read amount, date or reference. Enter them below.",
    );
  };

  const handleImagePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      setProofFile(null);
      return;
    }
    const validationErr = validateReceiptImageFile(file);
    if (validationErr) {
      setError(validationErr);
      e.target.value = "";
      setProofFile(null);
      return;
    }
    setError(null);
    setProofFile(file);

    setIsReading(true);
    setReceiptNote("Reading the image...");
    try {
      const { readReceiptImage } = await import("@/lib/ocr");
      fillFromReceipt(await readReceiptImage(file));
    } catch {
      setReceiptNote("Could not read the image. Enter the details below.");
    } finally {
      setIsReading(false);
    }
  };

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

      const trimmedRef = proofReference.trim();
      const payload = {
        amount: normalizedAmount,
        covers,
        ...(nextDueDate ? { next_due_date: nextDueDate } : {}),
        ...(trimmedRef ? { proof_reference: trimmedRef } : {}),
        ...(paidOn ? { paid_on: paidOn } : {}),
        ...(paidTime ? { paid_time: paidTime } : {}),
      };

      const familyBill = currentMode === "family" && familyId;
      if (familyBill) {
        await api.families.markBillPaid(familyId, bill.id, {
          ...payload,
          ...(payers ? { paid_by_user_id: paidBy ?? undefined } : {}),
        });
      } else {
        await api.bills.markPersonalPaid(bill.id, payload);
      }

      // The payment is saved by now, so a failed image must not look like a failed payment.
      if (proofFile && !isDemoAccount) {
        try {
          if (familyBill) {
            await api.families.uploadBillProof(familyId, bill.id, proofFile);
          } else {
            await api.bills.uploadProof(bill.id, proofFile);
          }
        } catch (err: unknown) {
          onSuccess();
          setUploadFailed(err instanceof Error ? err.message : "Upload failed.");
          return;
        }
      }

      onSuccess();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not record payment.");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (uploadFailed) {
    return (
      <Sheet title="Payment saved" onClose={onClose}>
        <div className={errorBox}>
          The receipt image did not upload: {uploadFailed}
        </div>
        <p className="text-sm text-gray-600">You can add it later from History.</p>
        <button
          type="button"
          onClick={onClose}
          className="w-full py-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-medium transition"
        >
          Done
        </button>
      </Sheet>
    );
  }

  return (
    <Sheet title="Did you pay?" onClose={onClose}>
      <div className="flex items-center justify-between p-3 rounded-xl bg-gray-50">
        <span className="font-medium">{bill.title}</span>
        <span className="font-semibold">{rupees(bill.amount)}</span>
      </div>

      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-gray-600">
          {bill.amount_varies
            ? "Amount changes each time — enter what you paid."
            : `Same ${rupees(bill.amount)}, or changed?`}
        </p>
        <button
          type="button"
          onClick={() => setShowPasteBox((prev) => !prev)}
          className="text-xs font-medium text-emerald-700 hover:underline shrink-0"
        >
          {showPasteBox ? "Hide receipt box" : "Paste receipt"}
        </button>
      </div>

      {showPasteBox && (
        <div className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-100 space-y-2">
          <label className="block text-xs text-gray-700">
            Paste UPI SMS or receipt text (read locally in your browser)
            <textarea
              rows={3}
              value={receiptText}
              onChange={(e) => setReceiptText(e.target.value)}
              placeholder="e.g. Paid ₹649.00 on 02 Jan 2027, UPI transaction ID: 400219847561"
              className={`${inputClass} text-xs`}
            />
          </label>
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => fillFromReceipt(receiptText)}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium transition"
            >
              Read receipt
            </button>
            {receiptNote && (
              <span className="text-xs text-gray-700 flex-1">{receiptNote}</span>
            )}
          </div>
        </div>
      )}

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
          Receipt / UTR reference (optional)
          <input
            type="text"
            maxLength={100}
            value={proofReference}
            onChange={(e) => setProofReference(e.target.value)}
            placeholder="e.g. 400219847561"
            className={inputClass}
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className={labelClass}>
            Paid on (optional)
            <input
              type="date"
              max={localToday()}
              value={paidOn}
              onChange={(e) => setPaidOn(e.target.value)}
              className={inputClass}
            />
          </label>
          <label className={labelClass}>
            Time (optional)
            <input
              type="time"
              value={paidTime}
              onChange={(e) => setPaidTime(e.target.value)}
              className={inputClass}
            />
          </label>
        </div>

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

        <div className="space-y-1">
          <div className="text-sm text-gray-700">
            Receipt image (JPG/PNG, max 1 MB, optional)
          </div>
          <input
            type="file"
            accept="image/png,image/jpeg,.png,.jpg,.jpeg"
            onChange={handleImagePick}
            disabled={isReading}
            aria-label="Receipt image"
            className="block w-full text-xs text-gray-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-gray-200 file:bg-white file:text-xs file:font-medium file:text-gray-700 hover:file:bg-gray-50"
          />
          <div className="text-xs text-gray-500">
            {isDemoAccount
              ? "Read on your device. Demo logins do not save the image."
              : "Read on your device, and saved with this bill."}
          </div>
          {receiptNote && !showPasteBox && (
            <div className="text-xs text-gray-700" role="status">
              {receiptNote}
            </div>
          )}
        </div>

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
            disabled={isSubmitting || isReading || (Boolean(payers) && !paidBy)}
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
