"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import Sheet from "@/components/Sheet";
import {
  inputClass,
  labelClass,
  primaryButton,
  errorBox,
} from "@/components/formStyles";

interface AddRadarModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  currentMode: "individual" | "family";
  familyId?: string;
}

export default function AddRadarModal({
  isOpen,
  onClose,
  onSuccess,
  currentMode,
  familyId,
}: AddRadarModalProps) {
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [dueDate, setDueDate] = useState(
    () => new Date(Date.now() + 86400000).toISOString().split("T")[0],
  );
  const [recurrenceInterval, setRecurrenceInterval] = useState<
    "NONE" | "MONTHLY" | "YEARLY"
  >("MONTHLY");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !amount.trim() || !dueDate) return;

    setError(null);
    setIsSubmitting(true);

    try {
      // Money is sent as a string with two decimals; the API rejects floats.
      const cleanAmount = amount.trim();
      if (!/^\d+(\.\d{1,2})?$/.test(cleanAmount) || Number(cleanAmount) === 0) {
        throw new Error("Enter an amount like 499 or 499.50");
      }
      const [rupees, paise = ""] = cleanAmount.split(".");
      const payload = {
        title: title.trim(),
        amount: `${rupees}.${paise.padEnd(2, "0")}`,
        due_date: dueDate,
        recurrence_interval: recurrenceInterval,
      };

      if (currentMode === "family" && familyId) {
        await api.families.createBill(familyId, payload);
      } else {
        await api.bills.createPersonal(payload);
      }

      onSuccess();
      onClose();
      setTitle("");
      setAmount("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not add the bill.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Sheet
      title={currentMode === "family" ? "Add family bill" : "Add bill"}
      onClose={onClose}
    >
      {error && <div className={errorBox}>{error}</div>}

      <form onSubmit={handleSubmit} className="space-y-3">
        <label className={labelClass}>
          Name
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Electricity"
            className={inputClass}
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className={labelClass}>
            Amount (₹)
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="2450"
              className={inputClass}
            />
          </label>
          <label className={labelClass}>
            Due date
            <input
              type="date"
              required
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              className={inputClass}
            />
          </label>
        </div>

        <label className={labelClass}>
          Repeats
          <select
            value={recurrenceInterval}
            onChange={(e) =>
              setRecurrenceInterval(
                e.target.value as "NONE" | "MONTHLY" | "YEARLY",
              )
            }
            className={inputClass}
          >
            <option value="MONTHLY">Every month</option>
            <option value="YEARLY">Every year</option>
            <option value="NONE">Just once</option>
          </select>
        </label>

        <button type="submit" disabled={isSubmitting} className={primaryButton}>
          {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
          Add bill
        </button>
      </form>
    </Sheet>
  );
}
