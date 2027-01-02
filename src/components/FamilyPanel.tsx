"use client";

import React from "react";
import { Users } from "lucide-react";
import { FamilyGroup, FamilyMember } from "@/lib/api";

interface FamilyPanelProps {
  family: FamilyGroup;
  members: FamilyMember[];
  selectedMemberId: string | null;
  onSelectMember: (userId: string | null) => void;
  onOpenMembers: () => void;
}

/**
 * Compact header card on the Family bills view: shows the group name, lets
 * mobile users filter bills by who paid them (wide screens show these in the
 * sidebar), and links to the Members screen for invites and management.
 */
export default function FamilyPanel({
  family,
  members,
  selectedMemberId,
  onSelectMember,
  onOpenMembers,
}: FamilyPanelProps) {
  return (
    <div className="mx-4 mt-4 p-4 rounded-2xl bg-emerald-50/60 border border-emerald-100 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="font-semibold text-gray-900">{family.group_name}</div>
        <button
          type="button"
          onClick={onOpenMembers}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-white border border-emerald-100 text-xs font-medium text-emerald-800 hover:bg-emerald-50 transition"
        >
          <Users className="w-3.5 h-3.5" />
          Members ({family.member_count})
        </button>
      </div>
      {/* Wide screens list the names in the sidebar instead. */}
      <div
        className="flex flex-wrap gap-2 lg:hidden"
        data-testid="family-members"
      >
        {members.length === 0 && (
          <span className="text-sm text-gray-600">
            {family.member_count} member{family.member_count === 1 ? "" : "s"}
          </span>
        )}
        {members.map((m) => (
          <button
            key={m.user_id}
            type="button"
            aria-pressed={selectedMemberId === m.user_id}
            onClick={() =>
              onSelectMember(
                selectedMemberId === m.user_id ? null : m.user_id,
              )
            }
            className={`px-3 py-1 rounded-full text-sm transition ${
              selectedMemberId === m.user_id
                ? "bg-emerald-600 text-white"
                : "bg-white border border-emerald-100 text-emerald-800"
            }`}
          >
            {m.display_name}
          </button>
        ))}
      </div>
    </div>
  );
}
