"use client";

import React from "react";
import { LogOut } from "lucide-react";
import { UserProfile } from "@/lib/api";

interface MobileHeaderProps {
  currentMode: "individual" | "family";
  onSwitchMode: (mode: "individual" | "family") => void;
  user: UserProfile | null;
  familyOnly: boolean;
  onLogout: () => void;
}

export default function MobileHeader({
  currentMode,
  onSwitchMode,
  user,
  familyOnly,
  onLogout,
}: MobileHeaderProps) {
  const tab = (mode: "individual" | "family", label: string) => (
    <button
      onClick={() => onSwitchMode(mode)}
      className={`py-2 rounded-lg text-sm font-medium transition ${
        currentMode === mode
          ? "bg-white text-emerald-700 shadow-sm"
          : "text-gray-500 hover:text-gray-800"
      }`}
    >
      {label}
    </button>
  );

  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur px-4 pt-4 pb-3 border-b border-gray-100 space-y-3 lg:fixed lg:inset-y-0 lg:left-0 lg:w-64 lg:border-b-0 lg:border-r">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-emerald-600 text-white flex items-center justify-center font-bold">
            M
          </div>
          <div>
            <div className="text-base font-semibold leading-tight">Mend</div>
            <div className="text-xs text-gray-500">
              Hi, {user?.display_name || "there"}
            </div>
          </div>
        </div>
        <button
          onClick={onLogout}
          title="Sign out"
          aria-label="Sign out"
          className="p-2 text-gray-400 hover:text-gray-700 rounded-lg hover:bg-gray-100 transition"
        >
          <LogOut className="w-4 h-4" />
        </button>
      </div>

      {!familyOnly && (
        <div className="grid grid-cols-2 p-1 bg-emerald-50 rounded-xl">
          {tab("individual", "Me")}
          {tab("family", "Family")}
        </div>
      )}
    </header>
  );
}
