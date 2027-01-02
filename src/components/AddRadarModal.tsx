"use client";

import React, { useMemo, useState } from "react";
import { Loader2, Search } from "lucide-react";
import { api, BillRadarItem } from "@/lib/api";
import { localToday } from "@/lib/dates";
import { parsePositiveRupees } from "@/lib/money";
import {
  KNOWN_SERVICES,
  KnownBillService,
  parseHttpsWebsiteUrl,
  ServiceCategory,
} from "@/lib/services";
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
  /** Set to change an existing bill instead of adding one. */
  editBill?: BillRadarItem;
}

type RecurrenceOption = "NONE" | "MONTHLY" | "QUARTERLY" | "YEARLY";

export default function AddRadarModal({
  isOpen,
  onClose,
  onSuccess,
  currentMode,
  familyId,
  editBill,
}: AddRadarModalProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [showSuggestions, setShowSuggestions] = useState(!editBill);
  const [selectedHint, setSelectedHint] = useState<string | null>(null);

  const [title, setTitle] = useState(editBill?.title ?? "");
  const [amount, setAmount] = useState(editBill?.amount ?? "");
  const [dueDate, setDueDate] = useState(
    () => editBill?.due_date ?? localToday(1),
  );
  const [websiteUrl, setWebsiteUrl] = useState(editBill?.website_url ?? "");
  const [amountVaries, setAmountVaries] = useState(
    editBill?.amount_varies ?? false,
  );
  const [category, setCategory] = useState<ServiceCategory>(
    (editBill?.category as ServiceCategory) ?? "utility",
  );
  const [recurrenceInterval, setRecurrenceInterval] =
    useState<RecurrenceOption>(
      (editBill?.recurrence_interval as RecurrenceOption) ?? "MONTHLY",
    );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filteredServices = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return KNOWN_SERVICES;
    return KNOWN_SERVICES.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.category.toLowerCase().includes(q),
    );
  }, [searchQuery]);

  if (!isOpen) return null;

  const resetForm = () => {
    setSearchQuery("");
    setShowSuggestions(true);
    setSelectedHint(null);
    setTitle("");
    setAmount("");
    setDueDate(localToday(1));
    setWebsiteUrl("");
    setAmountVaries(false);
    setCategory("utility");
    setRecurrenceInterval("MONTHLY");
    setError(null);
  };

  const applyService = (svc: KnownBillService) => {
    setTitle(svc.name);
    setCategory(svc.category);
    setWebsiteUrl(svc.websiteUrl);
    setAmountVaries(svc.amountVaries);
    setRecurrenceInterval(svc.defaultRecurrence);
    setSelectedHint(svc.hint ?? null);
    setShowSuggestions(false);
    setError(null);
  };

  const handleAddOwn = () => {
    if (searchQuery.trim() && !title.trim()) {
      setTitle(searchQuery.trim());
    }
    setSelectedHint(null);
    setShowSuggestions(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !amount.trim() || !dueDate) return;

    setError(null);
    setIsSubmitting(true);

    try {
      const normalizedAmount = parsePositiveRupees(amount);
      const urlCheck = parseHttpsWebsiteUrl(websiteUrl);
      if (urlCheck.error) {
        throw new Error(urlCheck.error);
      }

      const payload = {
        title: title.trim(),
        amount: normalizedAmount,
        due_date: dueDate,
        website_url: urlCheck.value,
        amount_varies: amountVaries,
        category,
        recurrence_interval: recurrenceInterval,
      };

      if (editBill) {
        // Send the date and repeat only when changed, so the repeat day is kept.
        const changes = {
          ...payload,
          due_date: dueDate === editBill.due_date ? undefined : dueDate,
          recurrence_interval:
            recurrenceInterval === editBill.recurrence_interval
              ? undefined
              : recurrenceInterval,
        };
        if (currentMode === "family" && familyId) {
          await api.families.updateBill(familyId, editBill.id, changes);
        } else {
          await api.bills.updatePersonal(editBill.id, changes);
        }
      } else if (currentMode === "family" && familyId) {
        await api.families.createBill(familyId, payload);
      } else {
        await api.bills.createPersonal(payload);
      }

      onSuccess();
      resetForm();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not add the bill.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Sheet
      title={
        editBill
          ? "Edit bill"
          : currentMode === "family"
            ? "Add family bill"
            : "Add bill"
      }
      onClose={() => {
        resetForm();
        onClose();
      }}
    >
      {error && <div className={errorBox}>{error}</div>}

      <div className={editBill ? "hidden" : "space-y-2"}>
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-gray-600">
            Pick a service or add your own
          </span>
          {!showSuggestions && (
            <button
              type="button"
              onClick={() => setShowSuggestions(true)}
              className="text-xs text-emerald-700 hover:underline"
            >
              Show list
            </button>
          )}
        </div>

        <div className="relative">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-3" />
          <input
            type="search"
            aria-label="Search service"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setShowSuggestions(true);
            }}
            placeholder="Search Netflix, Prime, Wi-Fi, Electricity..."
            className="w-full pl-9 pr-3 py-2 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600/20 focus:border-emerald-600"
          />
        </div>

        {showSuggestions && (
          <div className="max-h-36 overflow-y-auto rounded-xl border border-gray-100 divide-y divide-gray-100 bg-gray-50/40">
            {filteredServices.map((svc) => (
              <button
                key={svc.id}
                type="button"
                onClick={() => applyService(svc)}
                className="w-full px-3 py-2 text-left text-sm hover:bg-emerald-50 flex items-center justify-between gap-2 transition"
              >
                <span className="font-medium text-gray-900">{svc.name}</span>
                <span className="text-xs text-gray-500">
                  {svc.amountVaries ? "Changing" : "Fixed"}
                </span>
              </button>
            ))}
            <button
              type="button"
              onClick={handleAddOwn}
              className="w-full px-3 py-2 text-left text-sm font-medium text-emerald-700 hover:bg-emerald-50 transition"
            >
              Add my own{searchQuery.trim() ? `: "${searchQuery.trim()}"` : ""}
            </button>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-3 pt-1">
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
          Payment link (optional, https://)
          <input
            type="url"
            value={websiteUrl}
            onChange={(e) => setWebsiteUrl(e.target.value)}
            placeholder="https://..."
            className={inputClass}
          />
        </label>
        {selectedHint && (
          <p className="text-xs text-gray-500 -mt-1">{selectedHint}</p>
        )}

        <label className="flex items-center gap-2 text-sm text-gray-700 select-none">
          <input
            type="checkbox"
            checked={amountVaries}
            onChange={(e) => setAmountVaries(e.target.checked)}
            className="h-4 w-4 rounded border-gray-300 text-emerald-600 focus:ring-emerald-600"
          />
          Amount changes every time
        </label>

        <label className={labelClass}>
          Repeats
          <select
            value={recurrenceInterval}
            onChange={(e) =>
              setRecurrenceInterval(e.target.value as RecurrenceOption)
            }
            className={inputClass}
          >
            <option value="MONTHLY">Every month</option>
            <option value="QUARTERLY">Every 3 months</option>
            <option value="YEARLY">Every year</option>
            <option value="NONE">Just once</option>
          </select>
        </label>

        <button type="submit" disabled={isSubmitting} className={primaryButton}>
          {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
          {editBill ? "Save changes" : "Add bill"}
        </button>
      </form>
    </Sheet>
  );
}
