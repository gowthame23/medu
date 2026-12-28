"use client";

import React, { useEffect, useState } from "react";
import { Copy, Check, Loader2 } from "lucide-react";
import { api, FamilyGroup, FamilyMember } from "@/lib/api";
import { inputClass, errorBox } from "@/components/formStyles";

interface FamilyPanelProps {
  family: FamilyGroup;
}

/**
 * Members of the family, plus an invite box for admins. Mend does not send the
 * invite email itself: it makes a link that only works for that email address,
 * and the admin shares it however they like.
 */
export default function FamilyPanel({ family }: FamilyPanelProps) {
  const [members, setMembers] = useState<FamilyMember[]>([]);
  const [email, setEmail] = useState("");
  const [link, setLink] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [copied, setCopied] = useState(false);

  const isAdmin = family.my_role === "ADMIN";

  useEffect(() => {
    let active = true;
    api.families
      .listMembers(family.id)
      .then((m) => active && setMembers(m))
      .catch(() => active && setMembers([]));
    return () => {
      active = false;
    };
  }, [family.id]);

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    setIsSending(true);
    setError(null);
    setLink(null);
    try {
      const inv = await api.families.invite(family.id, email.trim());
      setLink(
        `${window.location.origin}/?invite=${encodeURIComponent(inv.invite_token)}`,
      );
      setEmail("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create the invite.",
      );
    } finally {
      setIsSending(false);
    }
  };

  const copyLink = async () => {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Copy failed. Select the link and copy it.");
    }
  };

  return (
    <div className="mx-4 mt-4 p-4 rounded-2xl bg-emerald-50/60 border border-emerald-100 space-y-3">
      <div>
        <div className="font-semibold">{family.group_name}</div>
        <div className="text-sm text-gray-600" data-testid="family-members">
          {members.length > 0
            ? members.map((m) => m.display_name).join(", ")
            : `${family.member_count} member${family.member_count === 1 ? "" : "s"}`}
        </div>
      </div>

      {isAdmin && (
        <form onSubmit={handleInvite} className="flex gap-2">
          <input
            type="email"
            required
            aria-label="Email to invite"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Invite by email"
            className={`${inputClass} mt-0`}
          />
          <button
            type="submit"
            disabled={isSending}
            className="px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition disabled:opacity-50 flex items-center"
          >
            {isSending ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              "Invite"
            )}
          </button>
        </form>
      )}

      {error && <div className={errorBox}>{error}</div>}

      {link && (
        <div className="space-y-1">
          <div className="text-sm text-gray-700">
            Send them this link (valid 7 days):
          </div>
          <div className="flex gap-2">
            <input
              readOnly
              value={link}
              aria-label="Invite link"
              data-testid="invite-link"
              onFocus={(e) => e.target.select()}
              className={`${inputClass} mt-0 text-xs`}
            />
            <button
              type="button"
              onClick={copyLink}
              aria-label="Copy link"
              className="px-3 rounded-xl bg-white border border-gray-200 text-gray-700 hover:bg-gray-50"
            >
              {copied ? (
                <Check className="w-4 h-4" />
              ) : (
                <Copy className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
