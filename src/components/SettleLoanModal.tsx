"use client";

import React, { useEffect, useState } from "react";
import { Loader2, CheckCircle2, Copy, Check } from "lucide-react";
import { api, LoanItem, LoanSettlement, SettlementPreview } from "@/lib/api";
import Sheet from "@/components/Sheet";
import { toPaise, formatPaise, rupees } from "@/lib/money";
import {
  inputClass,
  labelClass,
  primaryButton,
  errorBox,
} from "@/components/formStyles";

interface SettleLoanModalProps {
  loan: LoanItem;
  onClose: () => void;
  onSettled: () => void;
}

type Choice = "CHARGE" | "GRACE";

const today = () => new Date().toISOString().split("T")[0];

const fromPaise = (paise: number) =>
  `${Math.floor(paise / 100)}.${String(paise % 100).padStart(2, "0")}`;

export default function SettleLoanModal({
  loan,
  onClose,
  onSettled,
}: SettleLoanModalProps) {
  const [paidDate, setPaidDate] = useState(today);
  const [preview, setPreview] = useState<SettlementPreview | null>(null);
  const [choice, setChoice] = useState<Choice>("CHARGE");
  const [waivedInput, setWaivedInput] = useState("0.00");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [result, setResult] = useState<LoanSettlement | null>(null);
  const [copied, setCopied] = useState(false);

  // Ask the server for days late and the fee whenever the date changes.
  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        const p = await api.loans.settlementPreview(loan.id, paidDate);
        if (!active) return;
        setPreview(p);
        // "Waive" starts at the whole fee; the user can lower it.
        setWaivedInput(p.calculated_late_fee);
      } catch (err) {
        if (!active) return;
        setPreview(null);
        setError(
          err instanceof Error ? err.message : "Could not load the late fee.",
        );
      } finally {
        if (active) setIsLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [loan.id, paidDate]);

  const feePaise = preview ? toPaise(preview.calculated_late_fee) : 0;
  const principalPaise = preview ? toPaise(preview.principal_due) : 0;
  const hasFee = feePaise > 0;

  const waivedValid = /^\d+(\.\d{1,2})?$/.test(waivedInput.trim());
  const waivedPaise =
    choice === "GRACE" && waivedValid
      ? Math.min(toPaise(waivedInput.trim()), feePaise)
      : 0;
  const waivedTooBig =
    choice === "GRACE" && waivedValid && toPaise(waivedInput.trim()) > feePaise;
  const totalPaise = principalPaise + feePaise - waivedPaise;

  const handleConfirm = async () => {
    if (!preview) return;
    if (choice === "GRACE" && (!waivedValid || waivedTooBig)) {
      setError("The reduced amount must be between ₹0 and the late fee.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      const settled = await api.loans.settle(loan.id, {
        paid_date: paidDate,
        waived_fee: fromPaise(hasFee ? waivedPaise : 0),
        note: note.trim() || undefined,
      });
      setResult(settled);
      onSettled();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not mark this loan paid.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const copySummary = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.summary_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Copy failed. Select the text and copy it manually.");
    }
  };

  const who = loan.counterparty_name || loan.loan_name;
  const option = (selected: boolean) =>
    `block p-3 rounded-xl border cursor-pointer text-sm ${
      selected ? "border-emerald-500 bg-emerald-50" : "border-gray-200"
    }`;

  return (
    <Sheet title={`Mark paid · ${who}`} onClose={onClose}>
      {result ? (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-emerald-700 font-semibold">
            <CheckCircle2 className="w-5 h-5" />
            Paid. Nothing left to pay.
          </div>
          <div className="p-3 bg-gray-50 rounded-xl text-sm text-gray-800 select-all">
            {result.summary_text}
          </div>
          <button
            onClick={copySummary}
            className="w-full flex items-center justify-center gap-2 py-2.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 rounded-xl text-sm font-medium"
          >
            {copied ? (
              <Check className="w-4 h-4" />
            ) : (
              <Copy className="w-4 h-4" />
            )}
            {copied ? "Copied" : "Copy summary"}
          </button>
          <button onClick={onClose} className={primaryButton}>
            Done
          </button>
        </div>
      ) : (
        <>
          <label className={labelClass}>
            Paid back on
            <input
              type="date"
              value={paidDate}
              min={loan.start_date}
              max={today()}
              onChange={(e) => setPaidDate(e.target.value)}
              className={inputClass}
            />
          </label>

          {error && <div className={errorBox}>{error}</div>}

          {isLoading || !preview ? (
            <div className="py-6 flex justify-center">
              {isLoading && (
                <Loader2 className="w-5 h-5 animate-spin text-gray-400" />
              )}
            </div>
          ) : (
            <>
              <div className="p-3 rounded-xl bg-gray-50 space-y-1 text-sm">
                <div className="flex justify-between">
                  <span>Amount</span>
                  <span className="font-semibold">
                    {rupees(preview.principal_due)}
                  </span>
                </div>
                <div className="flex justify-between text-gray-600">
                  <span>Days late</span>
                  <span>{preview.days_late}</span>
                </div>
                {hasFee && (
                  <div className="flex justify-between text-rose-700">
                    <span>Late fee</span>
                    <span>{rupees(preview.calculated_late_fee)}</span>
                  </div>
                )}
              </div>

              {hasFee ? (
                <div className="space-y-2">
                  <label className={option(choice === "CHARGE")}>
                    <span className="flex items-center gap-2 font-medium">
                      <input
                        type="radio"
                        name="settle-choice"
                        checked={choice === "CHARGE"}
                        onChange={() => setChoice("CHARGE")}
                        className="accent-emerald-600"
                      />
                      Charge the late fee
                    </span>
                  </label>
                  <label className={option(choice === "GRACE")}>
                    <span className="flex items-center gap-2 font-medium">
                      <input
                        type="radio"
                        name="settle-choice"
                        checked={choice === "GRACE"}
                        onChange={() => setChoice("GRACE")}
                        className="accent-emerald-600"
                      />
                      Waive or reduce it
                    </span>
                    {choice === "GRACE" && (
                      <span className="block mt-2 ml-6">
                        <span className="block text-gray-600">Waive (₹)</span>
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          max={preview.calculated_late_fee}
                          value={waivedInput}
                          onChange={(e) => setWaivedInput(e.target.value)}
                          className={inputClass}
                        />
                        {waivedTooBig && (
                          <span className="block text-rose-700 mt-1">
                            Cannot be more than the late fee.
                          </span>
                        )}
                      </span>
                    )}
                  </label>
                </div>
              ) : (
                <p className="text-sm text-gray-600">
                  {preview.days_late > 0
                    ? "Late, but there is no late fee."
                    : "On time. No late fee."}
                </p>
              )}

              <input
                type="text"
                maxLength={300}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Note (optional)"
                className={inputClass}
              />

              <div className="flex items-center justify-between font-semibold">
                <span>Total</span>
                <span>₹{formatPaise(totalPaise)}</span>
              </div>

              <button
                onClick={handleConfirm}
                disabled={isSubmitting || waivedTooBig}
                className={primaryButton}
              >
                {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
                Confirm
              </button>
            </>
          )}
        </>
      )}
    </Sheet>
  );
}
