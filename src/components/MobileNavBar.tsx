"use client";

import React from "react";
import { Receipt, Landmark } from "lucide-react";

interface MobileNavBarProps {
  currentMode: "individual" | "family";
  activeTab: "dashboard" | "vault";
  setActiveTab: (tab: "dashboard" | "vault") => void;
  unpaidCount: number;
}

export default function MobileNavBar({
  currentMode,
  activeTab,
  setActiveTab,
  unpaidCount,
}: MobileNavBarProps) {
  // Loans are personal, so the tab only exists in "Me" mode.
  const showLoans = currentMode === "individual";

  const item = (
    tab: "dashboard" | "vault",
    label: string,
    Icon: typeof Receipt,
    badge = 0,
  ) => (
    <button
      onClick={() => setActiveTab(tab)}
      className={`flex-1 flex flex-col items-center gap-1 py-2 text-xs transition ${
        activeTab === tab
          ? "text-emerald-700 font-semibold"
          : "text-gray-400 hover:text-gray-600"
      }`}
    >
      <span className="relative">
        <Icon className="w-5 h-5" />
        {badge > 0 && (
          <span className="absolute -top-1 -right-2 min-w-4 h-4 px-1 rounded-full bg-emerald-600 text-white text-[10px] font-semibold flex items-center justify-center">
            {badge}
          </span>
        )}
      </span>
      {label}
    </button>
  );

  return (
    <nav className="fixed bottom-0 left-0 right-0 z-40 flex justify-center pointer-events-none">
      <div className="w-full max-w-md bg-white border-t border-gray-100 px-6 flex pointer-events-auto">
        {item("dashboard", "Bills", Receipt, unpaidCount)}
        {showLoans && item("vault", "Loans", Landmark)}
      </div>
    </nav>
  );
}
