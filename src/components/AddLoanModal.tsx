"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { api, LateFeeType, LoanDirection } from "@/lib/api";
import Sheet from "@/components/Sheet";
import {
  inputClass,
  labelClass,
  primaryButton,
  errorBox,
} from "@/components/formStyles";

interface AddLoanModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

const today = () => new Date().toISOString().split("T")[0];

/** "1500" or "1500.5" -> "1500.00" / "1500.50"; throws on anything else. */
function toMoney(value: string, label: string, allowZero = false): string {
  const clean = value.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) {
    throw new Error(`${label} must be a number with up to 2 decimal places`);
  }
  const [whole, frac = ""] = clean.split(".");
  const money = `${whole}.${frac.padEnd(2, "0")}`;
  if (!allowZero && Number(money) <= 0) {
    throw new Error(`${label} must be greater than zero`);
  }
  return money;
}

export default function AddLoanModal({
  isOpen,
  onClose,
  onSuccess,
}: AddLoanModalProps) {
  const [direction, setDirection] = useState<LoanDirection>("BORROWED");
  const [loanName, setLoanName] = useState("");
  const [principalAmount, setPrincipalAmount] = useState("");
  const [startDate, setStartDate] = useState(today);
  // Borrowed
  const [interestRate, setInterestRate] = useState("");
  const [tenureYears, setTenureYears] = useState("15");
  // LENT
  const [counterpartyName, setCounterpartyName] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [lateFeeType, setLateFeeType] = useState<LateFeeType>("NONE");
  const [lateFeeAmount, setLateFeeAmount] = useState("");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const isLent = direction === "LENT";

  const resetForm = () => {
    setLoanName("");
    setPrincipalAmount("");
    setInterestRate("");
    setCounterpartyName("");
    setDueDate("");
    setLateFeeType("NONE");
    setLateFeeAmount("");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      if (!loanName.trim()) throw new Error("Please give the loan a title");
      const principal = toMoney(principalAmount, "Amount");

      if (isLent) {
        if (!counterpartyName.trim()) {
          throw new Error("Who did you lend the money to?");
        }
        if (!dueDate) throw new Error("Please set the promised return date");
        if (dueDate < startDate) {
          throw new Error(
            "The return date cannot be before the date you lent it",
          );
        }
        const fee =
          lateFeeType === "NONE" ? "0.00" : toMoney(lateFeeAmount, "Late fee");

        await api.loans.create({
          direction: "LENT",
          loan_name: loanName.trim(),
          principal_amount: principal,
          start_date: startDate,
          counterparty_name: counterpartyName.trim(),
          due_date: dueDate,
          late_fee_type: lateFeeType,
          late_fee_amount: fee,
        });
      } else {
        const rate = toMoney(interestRate, "Interest rate", true);
        if (Number(rate) > 50) {
          throw new Error("Interest rate must be between 0% and 50%");
        }

        const cleanYears = tenureYears.trim();
        if (!/^\d+(\.\d+)?$/.test(cleanYears)) {
          throw new Error("Tenure years must be a positive number");
        }
        const [whole, frac] = cleanYears.split(".");
        const tenureMonths =
          parseInt(whole, 10) * 12 +
          (frac ? Math.round(Number(`0.${frac}`) * 12) : 0);
        if (tenureMonths <= 0 || tenureMonths > 600) {
          throw new Error(
            "Tenure must be between 1 month and 50 years (600 months)",
          );
        }

        await api.loans.create({
          direction: "BORROWED",
          loan_name: loanName.trim(),
          principal_amount: principal,
          interest_rate: rate,
          tenure_months: tenureMonths,
          start_date: startDate,
        });
      }

      onSuccess();
      onClose();
      resetForm();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to record loan.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Sheet title={isLent ? "Money I lent" : "Add loan"} onClose={onClose}>
      <div className="grid grid-cols-2 p-1 bg-emerald-50 rounded-xl text-sm">
        {(["BORROWED", "LENT"] as const).map((d) => (
          <button
            key={d}
            type="button"
            onClick={() => {
              setDirection(d);
              setError(null);
            }}
            className={`py-2 rounded-lg font-medium transition ${
              direction === d
                ? "bg-white text-emerald-700 shadow-sm"
                : "text-gray-500 hover:text-gray-800"
            }`}
          >
            {d === "BORROWED" ? "I borrowed (I owe)" : "I lent (owed to me)"}
          </button>
        ))}
      </div>

      {error && <div className={errorBox}>{error}</div>}

      <form onSubmit={handleSubmit} className="space-y-3">
        <label className={labelClass}>
          {isLent ? "What for" : "Loan name"}
          <input
            type="text"
            required
            maxLength={100}
            value={loanName}
            onChange={(e) => setLoanName(e.target.value)}
            placeholder={isLent ? "Bike repair" : "Home loan"}
            className={inputClass}
          />
        </label>

        {isLent && (
          <label className={labelClass}>
            Lent to
            <input
              type="text"
              required
              maxLength={100}
              value={counterpartyName}
              onChange={(e) => setCounterpartyName(e.target.value)}
              placeholder="Rahul"
              className={inputClass}
            />
          </label>
        )}

        <div className="grid grid-cols-2 gap-3">
          <label className={labelClass}>
            {isLent ? "Amount (₹)" : "Amount left (₹)"}
            <input
              type="number"
              step="0.01"
              min="1"
              required
              value={principalAmount}
              onChange={(e) => setPrincipalAmount(e.target.value)}
              placeholder={isLent ? "10000" : "4300000"}
              className={inputClass}
            />
          </label>
          <label className={labelClass}>
            {isLent ? "Date lent" : "Start date"}
            <input
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className={inputClass}
            />
          </label>
        </div>

        {isLent ? (
          <>
            <label className={labelClass}>
              Pay back by
              <input
                type="date"
                required
                min={startDate}
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className={inputClass}
              />
            </label>

            <div className="grid grid-cols-2 gap-3">
              <label className={labelClass}>
                Late fee
                <select
                  value={lateFeeType}
                  onChange={(e) =>
                    setLateFeeType(e.target.value as LateFeeType)
                  }
                  className={inputClass}
                >
                  <option value="NONE">None</option>
                  <option value="PER_DAY">Per day</option>
                  <option value="PER_MONTH">Per month</option>
                </select>
              </label>
              {lateFeeType !== "NONE" && (
                <label className={labelClass}>
                  Fee (₹)
                  <input
                    type="number"
                    step="0.01"
                    min="1"
                    required
                    value={lateFeeAmount}
                    onChange={(e) => setLateFeeAmount(e.target.value)}
                    placeholder={lateFeeType === "PER_DAY" ? "100" : "500"}
                    className={inputClass}
                  />
                </label>
              )}
            </div>
          </>
        ) : (
          <div className="grid grid-cols-2 gap-3">
            <label className={labelClass}>
              Interest (% a year)
              <input
                type="number"
                step="0.01"
                min="0"
                max="50"
                required
                value={interestRate}
                onChange={(e) => setInterestRate(e.target.value)}
                placeholder="8.5"
                className={inputClass}
              />
            </label>
            <label className={labelClass}>
              Years left
              <input
                type="number"
                step="0.5"
                min="0.5"
                max="50"
                required
                value={tenureYears}
                onChange={(e) => setTenureYears(e.target.value)}
                placeholder="15"
                className={inputClass}
              />
            </label>
          </div>
        )}

        <button type="submit" disabled={isSubmitting} className={primaryButton}>
          {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
          Save
        </button>
      </form>
    </Sheet>
  );
}
