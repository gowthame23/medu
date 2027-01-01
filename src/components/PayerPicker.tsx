"use client";

import React from "react";
import { FamilyMember } from "@/lib/api";

interface PayerPickerProps {
  label: string;
  payers: FamilyMember[];
  selected: string | null;
  onSelect: (userId: string) => void;
}

/** The family login is shared, so it has to say which member is paying. */
export default function PayerPicker({
  label,
  payers,
  selected,
  onSelect,
}: PayerPickerProps) {
  return (
    <div className="space-y-2">
      <p className="text-sm text-gray-600">{label}</p>
      <div className="grid grid-cols-2 gap-2">
        {payers.map((p) => (
          <button
            key={p.user_id}
            type="button"
            aria-pressed={selected === p.user_id}
            onClick={() => onSelect(p.user_id)}
            className={`py-2.5 rounded-xl text-sm font-medium transition ${
              selected === p.user_id
                ? "bg-emerald-600 text-white"
                : "bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
            }`}
          >
            {p.display_name}
          </button>
        ))}
      </div>
    </div>
  );
}
