"use client";

import React, { useState, useEffect } from "react";
import { Check, Copy, ExternalLink, Loader2, LogOut, Trash2, Users } from "lucide-react";
import {
  api,
  FamilyGroup,
  FamilyInvitationItem,
  FamilyMember,
} from "@/lib/api";
import { inputClass, errorBox } from "@/components/formStyles";

interface MembersViewProps {
  family: FamilyGroup | null;
  members: FamilyMember[];
  currentUserId: string;
  onRefreshFamily: () => void;
  onLeftFamily: () => void;
}

/**
 * Household members screen: view who is in the family, create 7-day invite links
 * (with WhatsApp and copy buttons), cancel pending invites, adjust roles, remove
 * members, or leave the family. Locked demo logins stay protected on the server.
 */
export default function MembersView({
  family,
  members,
  currentUserId,
  onRefreshFamily,
  onLeftFamily,
}: MembersViewProps) {
  const [newFamilyName, setNewFamilyName] = useState("");
  const [creatingFamily, setCreatingFamily] = useState(false);

  const [email, setEmail] = useState("");
  const [createdInvite, setCreatedInvite] = useState<{
    email: string;
    link: string;
  } | null>(null);
  const [invitations, setInvitations] = useState<FamilyInvitationItem[]>([]);
  const [copied, setCopied] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = family?.my_role === "ADMIN";
  const currentMember = members.find((m) => m.user_id === currentUserId);
  const isCurrentDemo = Boolean(currentMember?.is_demo_account);

  const loadInvitations = async () => {
    if (!family || !isAdmin) return;
    try {
      const list = await api.families.listInvitations(family.id);
      setInvitations(list.filter((inv) => inv.status === "PENDING"));
    } catch {
      // Errors when loading pending invites are non-fatal for viewing members.
    }
  };

  useEffect(() => {
    if (!family || !isAdmin) return;
    let isMounted = true;
    const familyId = family.id;
    async function fetchPending() {
      try {
        const list = await api.families.listInvitations(familyId);
        if (isMounted) {
          setInvitations(list.filter((inv) => inv.status === "PENDING"));
        }
      } catch {
        // Errors when loading pending invites are non-fatal for viewing members.
      }
    }
    fetchPending();
    return () => {
      isMounted = false;
    };
  }, [family, isAdmin]);

  const handleCreateFamily = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newFamilyName.trim();
    if (!trimmed) return;
    setCreatingFamily(true);
    setError(null);
    try {
      await api.families.create(trimmed);
      setNewFamilyName("");
      onRefreshFamily();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create family group.",
      );
    } finally {
      setCreatingFamily(false);
    }
  };

  if (!family) {
    return (
      <div className="px-4 pt-4 pb-24 max-w-lg space-y-4">
        <div className="p-5 rounded-2xl bg-white border border-gray-100 shadow-sm space-y-3">
          <div className="flex items-center gap-2 text-gray-900 font-semibold">
            <Users className="w-5 h-5 text-emerald-600" />
            Create a family group
          </div>
          <p className="text-sm text-gray-600">
            Share household bills in one place while keeping your own bills and
            loans private.
          </p>
          {error && <div className={errorBox}>{error}</div>}
          <form onSubmit={handleCreateFamily} className="flex gap-2">
            <input
              type="text"
              required
              value={newFamilyName}
              onChange={(e) => setNewFamilyName(e.target.value)}
              placeholder="e.g. Home"
              aria-label="Family group name"
              className={`${inputClass} mt-0`}
            />
            <button
              type="submit"
              disabled={creatingFamily}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition disabled:opacity-50 shrink-0"
            >
              {creatingFamily ? "Creating..." : "Create"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    const invitedEmail = email.trim();
    if (!invitedEmail) return;
    setIsSending(true);
    setError(null);
    setCreatedInvite(null);
    try {
      const inv = await api.families.invite(family.id, invitedEmail);
      const token = inv.invite_token || "";
      setCreatedInvite({
        email: inv.email,
        link: `${window.location.origin}/?invite=${encodeURIComponent(token)}`,
      });
      setEmail("");
      await loadInvitations();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create the invite.",
      );
    } finally {
      setIsSending(false);
    }
  };

  const copyLink = async () => {
    if (!createdInvite) return;
    try {
      await navigator.clipboard.writeText(createdInvite.link);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Copy failed. Select the link and copy it.");
    }
  };

  const handleCancelInvite = async (inv: FamilyInvitationItem) => {
    if (!confirm(`Cancel invite for ${inv.email}?`)) return;
    setBusyId(inv.id);
    setError(null);
    try {
      await api.families.cancelInvitation(family.id, inv.id);
      setInvitations((prev) => prev.filter((item) => item.id !== inv.id));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not cancel the invite.",
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleRoleToggle = async (member: FamilyMember) => {
    const nextRole = member.role === "ADMIN" ? "MEMBER" : "ADMIN";
    setBusyId(member.user_id);
    setError(null);
    try {
      await api.families.updateMemberRole(family.id, member.user_id, nextRole);
      onRefreshFamily();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not change role.",
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleRemove = async (member: FamilyMember) => {
    if (!confirm(`Remove ${member.display_name} from ${family.group_name}?`))
      return;
    setBusyId(member.user_id);
    setError(null);
    try {
      await api.families.removeMember(family.id, member.user_id);
      onRefreshFamily();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not remove member.",
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleLeave = async () => {
    if (!confirm(`Leave ${family.group_name}?`)) return;
    setLeaving(true);
    setError(null);
    try {
      await api.families.leave(family.id);
      onLeftFamily();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not leave the family.",
      );
    } finally {
      setLeaving(false);
    }
  };

  const whatsappUrl = createdInvite
    ? `https://wa.me/?text=${encodeURIComponent(
        `Join ${family.group_name} on Mend. Sign up or sign in with ${createdInvite.email}, then open: ${createdInvite.link}`,
      )}`
    : null;

  return (
    <div className="space-y-4 px-4 pt-4 pb-24">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">
          {family.group_name} · Members
        </h2>
        <p className="text-xs text-gray-500">
          {members.length} member{members.length === 1 ? "" : "s"}
        </p>
      </div>

      {error && <div className={errorBox}>{error}</div>}

      <ul
        data-testid="members-list"
        className="space-y-2"
      >
        {members.map((m) => {
          const isMe = m.user_id === currentUserId;
          const protectedDemo = Boolean(m.is_demo_account);
          const roleDisabled =
            busyId === m.user_id ||
            protectedDemo ||
            Boolean(m.is_family_account && m.role === "MEMBER");

          return (
            <li
              key={m.user_id}
              data-testid={`member-row-${m.email}`}
              className="p-4 rounded-2xl bg-white border border-gray-100 shadow-sm flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-gray-900 truncate">
                    {m.display_name}
                    {isMe ? " (You)" : ""}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                      m.role === "ADMIN"
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-gray-100 text-gray-600"
                    }`}
                  >
                    {m.role === "ADMIN" ? "Admin" : "Member"}
                  </span>
                  {m.is_family_account && (
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-100 text-emerald-800">
                      shared
                    </span>
                  )}
                  {protectedDemo && (
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-gray-100 text-gray-500">
                      demo
                    </span>
                  )}
                </div>
                <div className="text-xs text-gray-500 truncate mt-0.5">
                  {m.email}
                </div>
              </div>

              {isAdmin && !isMe && (
                <div className="flex items-center gap-2 shrink-0">
                  {!m.is_family_account && (
                    <button
                      type="button"
                      disabled={roleDisabled}
                      title={
                        protectedDemo
                          ? "Demo logins cannot change roles"
                          : undefined
                      }
                      onClick={() => handleRoleToggle(m)}
                      className="px-3 py-1.5 rounded-xl border border-gray-200 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-40 transition"
                    >
                      {m.role === "ADMIN" ? "Make member" : "Make admin"}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busyId === m.user_id || protectedDemo}
                    title={
                      protectedDemo
                        ? "Demo logins cannot be removed"
                        : "Remove member"
                    }
                    aria-label={`Remove ${m.display_name}`}
                    onClick={() => handleRemove(m)}
                    className="p-2 rounded-xl border border-gray-200 text-gray-500 hover:text-rose-600 hover:border-rose-200 disabled:opacity-40 transition"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      {isAdmin && (
        <div className="p-4 rounded-2xl bg-emerald-50/60 border border-emerald-100 space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-gray-900">
              Invite by email
            </h3>
            <p className="text-xs text-gray-600 mt-0.5">
              Creates a 7-day link that works only for that email address. Tell
              them to sign up or sign in with it first.
            </p>
          </div>

          <form onSubmit={handleInvite} className="flex gap-2">
            <input
              type="email"
              required
              aria-label="Email to invite"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
              className={`${inputClass} mt-0`}
            />
            <button
              type="submit"
              disabled={isSending}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition disabled:opacity-50 flex items-center shrink-0"
            >
              {isSending ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                "Invite"
              )}
            </button>
          </form>

          {createdInvite && (
            <div className="p-3 rounded-xl bg-white border border-emerald-100 space-y-2">
              <div className="text-xs text-gray-700">
                Invite link for{" "}
                <span className="font-medium">{createdInvite.email}</span> (valid
                7 days). They must sign up with{" "}
                <span className="font-medium">{createdInvite.email}</span>.
              </div>
              <input
                readOnly
                value={createdInvite.link}
                aria-label="Invite link"
                data-testid="invite-link"
                onFocus={(e) => e.target.select()}
                className={`${inputClass} mt-0 text-xs`}
              />
              <div className="flex flex-wrap gap-2">
                {whatsappUrl && (
                  <a
                    href={whatsappUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium transition"
                  >
                    Share on WhatsApp
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
                <button
                  type="button"
                  onClick={copyLink}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-gray-200 text-gray-700 hover:bg-gray-50 text-xs font-medium transition"
                >
                  {copied ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-emerald-600" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" />
                      Copy link
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {invitations.length > 0 && (
            <div className="pt-2 border-t border-emerald-100 space-y-2">
              <div className="text-xs font-medium text-gray-700">
                Pending invites ({invitations.length})
              </div>
              <ul className="space-y-1.5">
                {invitations.map((inv) => (
                  <li
                    key={inv.id}
                    className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-white border border-emerald-100 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-gray-900 truncate">
                        {inv.email}
                      </div>
                      <div className="text-gray-500">
                        Expires {inv.expires_at.slice(0, 10)}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={busyId === inv.id}
                      onClick={() => handleCancelInvite(inv)}
                      className="px-2.5 py-1 rounded-lg border border-gray-200 text-gray-700 hover:text-rose-600 hover:border-rose-200 disabled:opacity-40 transition shrink-0"
                    >
                      Cancel
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="p-4 rounded-2xl bg-white border border-gray-100 shadow-sm flex items-center justify-between gap-3">
        <div>
          <div className="text-sm font-medium text-gray-900">Leave family</div>
          <div className="text-xs text-gray-500">
            {isCurrentDemo
              ? "Demo logins cannot leave the family."
              : "Stop seeing and sharing bills with this group."}
          </div>
        </div>
        <button
          type="button"
          disabled={leaving || isCurrentDemo}
          onClick={handleLeave}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-gray-200 text-xs font-medium text-rose-600 hover:bg-rose-50 disabled:opacity-40 transition shrink-0"
        >
          <LogOut className="w-3.5 h-3.5" />
          {leaving ? "Leaving..." : "Leave family"}
        </button>
      </div>
    </div>
  );
}
