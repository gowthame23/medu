"use client";

import React from "react";
import { Receipt, Landmark, History, Users } from "lucide-react";
import { FamilyMember } from "@/lib/api";

interface MobileNavBarProps {
  currentMode: "individual" | "family";
  activeTab: "dashboard" | "vault" | "history" | "members";
  setActiveTab: (tab: "dashboard" | "vault" | "history" | "members") => void;
  unpaidCount: number;
  familyOnly: boolean;
  /** Family members, listed under Bills on wide screens. Empty in "Me" mode. */
  members: FamilyMember[];
  selectedMemberId: string | null;
  onSelectMember: (userId: string | null) => void;
}

export default function MobileNavBar({
  currentMode,
  activeTab,
  setActiveTab,
  unpaidCount,
  familyOnly,
  members,
  selectedMemberId,
  onSelectMember,
}: MobileNavBarProps) {
  // Loans are personal, so the tab only exists in "Me" mode.
  const showLoans = currentMode === "individual";

  const item = (
    tab: "dashboard" | "vault" | "history" | "members",
    label: string,
    Icon: typeof Receipt,
    badge = 0,
  ) => (
    <button
      onClick={() => {
        setActiveTab(tab);
        onSelectMember(null);
      }}
      className={`flex-1 flex flex-col items-center gap-1 py-2 text-xs transition lg:flex-none lg:flex-row lg:gap-3 lg:px-3 lg:rounded-lg lg:text-sm ${
        activeTab === tab
          ? "text-emerald-700 font-semibold lg:bg-emerald-50"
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
    <nav
      className={`fixed bottom-0 left-0 right-0 z-40 flex justify-center pointer-events-none lg:bottom-auto lg:right-auto lg:w-64 ${
        familyOnly ? "lg:top-20" : "lg:top-36"
      }`}
    >
      <div className="w-full max-w-md bg-white border-t border-gray-100 px-6 flex pointer-events-auto lg:flex-col lg:gap-1 lg:border-0 lg:bg-transparent lg:px-4">
        {item("dashboard", "Bills", Receipt, unpaidCount)}
        {members.length > 0 && (
          <div className="hidden lg:flex flex-col gap-1 pl-8">
            {members.map((m) => (
              <button
                key={m.user_id}
                onClick={() => {
                  setActiveTab("dashboard");
                  onSelectMember(m.user_id);
                }}
                aria-pressed={selectedMemberId === m.user_id}
                className={`text-left px-3 py-1.5 rounded-lg text-sm transition ${
                  selectedMemberId === m.user_id
                    ? "bg-emerald-600 text-white"
                    : "text-gray-600 hover:bg-emerald-50"
                }`}
              >
                {m.display_name}
              </button>
            ))}
          </div>
        )}
        {currentMode === "family" && item("members", "Members", Users)}
        {showLoans && item("vault", "Loans", Landmark)}
        {showLoans && item("history", "History", History)}
      </div>
    </nav>
  );
}
