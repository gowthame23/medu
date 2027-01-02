"use client";

import React, { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import MobileHeader from "@/components/MobileHeader";
import MobileNavBar from "@/components/MobileNavBar";
import DashboardView from "@/components/DashboardView";
import HistoryView from "@/components/HistoryView";
import LiabilitiesVaultView from "@/components/LiabilitiesVaultView";
import AddRadarModal from "@/components/AddRadarModal";
import AddLoanModal from "@/components/AddLoanModal";
import VerificationBanner from "@/components/VerificationBanner";
import OverdueBanner from "@/components/OverdueBanner";
import FamilyPanel from "@/components/FamilyPanel";
import MembersView from "@/components/MembersView";
import {
  api,
  BillRadarItem,
  LoanItem,
  FamilyGroup,
  FamilyMember,
} from "@/lib/api";
import { Loader2 } from "lucide-react";
import { listAllFamilyBills, listAllPersonalBills } from "@/lib/bills";

const INVITE_KEY = "mend_pending_invite";
const VIEW_KEY = "mend_return_to_family";
const REFRESH_MS = 15_000;

/** An invite link is /?invite=<token>. Keep the token across the login redirect. */
function takeInviteFromUrl() {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  const token = url.searchParams.get("invite");
  if (token) {
    sessionStorage.setItem(INVITE_KEY, token);
    url.searchParams.delete("invite");
    window.history.replaceState(null, "", url.pathname + url.search);
  }
}

export default function Home() {
  const router = useRouter();
  const { user, loading, logout, refreshUser } = useAuth();

  // "individual" shows my own bills and loans; "family" shows shared bills.
  // The payment page sets this after a family bill, to come back to that view.
  // The server render and first paint show only a spinner, so reading it is safe.
  const [selectedMode, setCurrentMode] = useState<"individual" | "family">(() =>
    typeof window !== "undefined" && sessionStorage.getItem(VIEW_KEY)
      ? "family"
      : "individual",
  );
  // The family's main account has no private space, so it is always in family mode.
  const familyOnly = user?.has_private_space === false;
  const currentMode = familyOnly ? "family" : selectedMode;
  const [activeTab, setActiveTab] = useState<
    "dashboard" | "vault" | "history" | "members"
  >("dashboard");

  const [familyGroups, setFamilyGroups] = useState<FamilyGroup[]>([]);
  const [activeFamilyId, setActiveFamilyId] = useState<string | null>(null);
  const activeFamily =
    familyGroups.find((g) => g.id === activeFamilyId) ||
    familyGroups[0] ||
    null;
  const [members, setMembers] = useState<FamilyMember[]>([]);
  // A picked name shows the bills that member paid.
  const [selectedMemberId, setSelectedMemberId] = useState<string | null>(null);
  // The shared family login is not a person, so it is not listed as a payer.
  const shownMembers =
    currentMode === "family"
      ? members.filter((m) => !m.is_family_account)
      : [];
  const selectedMember =
    shownMembers.find((m) => m.user_id === selectedMemberId) || null;
  const [inviteMessage, setInviteMessage] = useState<{
    text: string;
    ok: boolean;
  } | null>(null);

  const [upcomingBills, setUpcomingBills] = useState<BillRadarItem[]>([]);
  const [allBills, setAllBills] = useState<BillRadarItem[]>([]);
  const [loans, setLoans] = useState<LoanItem[]>([]);
  // Family bills, loaded in "Me" mode so History includes what I paid there.
  const [familyPaid, setFamilyPaid] = useState<BillRadarItem[]>([]);

  const [isAddRadarOpen, setIsAddRadarOpen] = useState<boolean>(false);
  const [isAddLoanOpen, setIsAddLoanOpen] = useState<boolean>(false);
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);
  const [familyRefreshTrigger, setFamilyRefreshTrigger] = useState<number>(0);
  const [familyError, setFamilyError] = useState<boolean>(false);
  const [dataError, setDataError] = useState<boolean>(false);
  const skipAutoCreateRef = useRef<boolean>(false);

  // Called when switching Me/Family or family: drop the old view's bills at once,
  // so they never show under the other view's heading while the new ones load.
  const clearBills = () => {
    setUpcomingBills([]);
    setAllBills([]);
    setMembers([]);
    setSelectedMemberId(null);
    setDataError(false);
  };

  const refreshDashboard = useCallback(() => {
    setRefreshTrigger((prev) => prev + 1);
  }, []);

  useEffect(() => {
    takeInviteFromUrl();
    sessionStorage.removeItem(VIEW_KEY);
  }, []);

  // Pick up other people's changes: every few seconds, and on coming back to the tab.
  useEffect(() => {
    const refreshIfVisible = () => {
      if (document.visibilityState === "visible") refreshDashboard();
    };
    const timer = setInterval(refreshIfVisible, REFRESH_MS);
    document.addEventListener("visibilitychange", refreshIfVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshIfVisible);
    };
  }, [refreshDashboard]);

  useEffect(() => {
    if (!loading && !user) {
      router.push("/login");
    }
  }, [loading, user, router]);

  // Accept a pending invite first, then load families. A new user with no
  // family and no invite gets an empty household of their own.
  useEffect(() => {
    if (!user) return;
    let isMounted = true;

    async function loadFamilies() {
      let joinedId: string | null = null;
      const token = sessionStorage.getItem(INVITE_KEY);
      if (token) {
        sessionStorage.removeItem(INVITE_KEY);
        try {
          const joined = await api.families.acceptInvite(token);
          joinedId = joined.id;
          if (isMounted)
            setInviteMessage({
              text: `You joined ${joined.group_name}`,
              ok: true,
            });
        } catch (err) {
          if (isMounted)
            setInviteMessage({
              text:
                err instanceof Error
                  ? err.message
                  : "This invite did not work.",
              ok: false,
            });
        }
      }

      try {
        let groups = await api.families.list();
        if (groups.length === 0 && !skipAutoCreateRef.current) {
          groups = [
            await api.families.create(`${user?.display_name || "My"}'s family`),
          ];
        }
        if (!isMounted) return;
        setFamilyGroups(groups);
        setFamilyError(false);
        if (joinedId) {
          setActiveFamilyId(joinedId);
          setCurrentMode("family");
          setActiveTab("dashboard");
        }
      } catch (err) {
        console.error("Failed to load families:", err);
        if (isMounted) setFamilyError(true);
      }
    }

    loadFamilies();

    return () => {
      isMounted = false;
    };
  }, [user, familyRefreshTrigger]);

  // Personal and family data are loaded separately; loans are never loaded in family mode.
  useEffect(() => {
    if (!user) return;
    let isMounted = true;
    const activeId = activeFamily?.id;

    async function loadData() {
      try {
        if (currentMode === "individual") {
          const [soon, all, loanData, shared] = await Promise.all([
            api.bills.getRadar(7),
            listAllPersonalBills(),
            api.loans.list(),
            activeId ? listAllFamilyBills(activeId) : [],
          ]);
          if (isMounted) {
            setUpcomingBills(soon);
            setAllBills(all);
            setLoans(loanData);
            setFamilyPaid(shared);
            setDataError(false);
          }
        } else {
          if (isMounted) setLoans([]);
          if (activeId) {
            const [soon, all, people] = await Promise.all([
              api.families.getRadar(activeId, 7),
              listAllFamilyBills(activeId),
              api.families.listMembers(activeId),
            ]);
            if (isMounted) {
              setUpcomingBills(soon);
              setAllBills(all);
              setMembers(people);
              setDataError(false);
            }
          }
        }
      } catch (err) {
        console.error("Dashboard refresh error:", err);
        if (isMounted) setDataError(true);
      }
    }

    loadData();

    return () => {
      isMounted = false;
    };
  }, [user, currentMode, activeFamily?.id, refreshTrigger]);

  if (loading || !user) {
    return (
      <div className="flex-1 flex items-center justify-center min-h-screen">
        <Loader2 className="w-6 h-6 animate-spin text-emerald-600" />
      </div>
    );
  }

  const unpaidCount = upcomingBills.filter((b) => !b.is_paid).length;

  return (
    <div className="flex-1 flex flex-col min-h-screen bg-white relative pb-16 lg:pb-0 lg:pl-64">
      <MobileHeader
        currentMode={currentMode}
        onSwitchMode={(mode) => {
          if (mode !== currentMode) clearBills();
          setCurrentMode(mode);
          setActiveTab("dashboard");
          setSelectedMemberId(null);
        }}
        user={user}
        familyOnly={familyOnly}
        onLogout={logout}
      />

      <div className="flex-1 flex flex-col w-full lg:max-w-4xl lg:mx-auto lg:py-4">
      <VerificationBanner user={user} onRefreshUser={refreshUser} />
      <OverdueBanner refreshTrigger={refreshTrigger} />

      {(familyError || dataError) && (
        <div
          role="alert"
          data-testid="load-error"
          className="mx-4 mt-3 px-3 py-2 rounded-xl bg-rose-50 border border-rose-100 text-sm text-rose-700 flex items-center justify-between gap-2"
        >
          <span>Could not reach the server</span>
          <button
            type="button"
            onClick={() => {
              if (familyError || familyGroups.length === 0) {
                setFamilyRefreshTrigger((prev) => prev + 1);
              }
              refreshDashboard();
            }}
            className="px-3 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium transition shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {inviteMessage && (
        <div
          className={`mx-4 mt-3 px-3 py-2 rounded-xl text-sm flex justify-between ${
            inviteMessage.ok
              ? "bg-emerald-50 text-emerald-800"
              : "bg-rose-50 text-rose-700"
          }`}
        >
          <span>{inviteMessage.text}</span>
          <button onClick={() => setInviteMessage(null)} aria-label="Dismiss">
            ×
          </button>
        </div>
      )}

      {currentMode === "family" && familyGroups.length > 1 && (
        <div className="mx-4 mt-4">
          <select
            aria-label="Choose family"
            value={activeFamily?.id}
            onChange={(e) => {
              clearBills();
              setActiveFamilyId(e.target.value);
            }}
            className="w-full px-3 py-2 border border-gray-200 rounded-xl text-sm bg-white"
          >
            {familyGroups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.group_name}
              </option>
            ))}
          </select>
        </div>
      )}

      {currentMode === "family" &&
        activeFamily &&
        activeTab === "dashboard" &&
        !selectedMember && (
          <FamilyPanel
            key={activeFamily.id}
            family={activeFamily}
            members={shownMembers}
            selectedMemberId={selectedMemberId}
            onSelectMember={setSelectedMemberId}
            onOpenMembers={() => {
              setSelectedMemberId(null);
              setActiveTab("members");
            }}
          />
        )}

      <main className="flex-1">
        {selectedMember ? (
          <HistoryView
            title={`Paid by ${selectedMember.display_name}`}
            note="Family bills only. Private bills stay private."
            isDemoAccount={Boolean(user.is_demo_account)}
            onRefresh={refreshDashboard}
            payments={allBills.filter(
              (b) => b.paid_by_user_id === selectedMember.user_id,
            )}
          />
        ) : currentMode === "family" && (activeTab === "members" || (!activeFamily && !familyError)) ? (
          <MembersView
            key={activeFamily?.id || "no-family"}
            family={activeFamily}
            members={members}
            currentUserId={user.id}
            onRefreshFamily={() => {
              setFamilyRefreshTrigger((prev) => prev + 1);
              refreshDashboard();
            }}
            onLeftFamily={() => {
              skipAutoCreateRef.current = true;
              clearBills();
              setActiveFamilyId(null);
              setSelectedMemberId(null);
              setActiveTab("dashboard");
              if (!familyOnly) setCurrentMode("individual");
              setFamilyRefreshTrigger((prev) => prev + 1);
              refreshDashboard();
            }}
          />
        ) : activeTab === "history" && currentMode === "individual" ? (
          <HistoryView
            title="My payments"
            note="Family and private bills you paid. Only you see this page."
            isDemoAccount={Boolean(user.is_demo_account)}
            onRefresh={refreshDashboard}
            payments={[...allBills, ...familyPaid].filter(
              (b) => b.paid_by_user_id === user.id,
            )}
          />
        ) : activeTab === "dashboard" || currentMode === "family" ? (
          <DashboardView
            currentMode={currentMode}
            upcomingBills={upcomingBills}
            allBills={allBills}
            onOpenAddRadar={() => setIsAddRadarOpen(true)}
            onRefreshDashboard={refreshDashboard}
            familyId={activeFamily?.id}
            canMarkPaid={true}
            canDelete={
              currentMode === "individual" || activeFamily?.my_role === "ADMIN"
            }
            payers={familyOnly ? shownMembers : undefined}
            isDemoAccount={Boolean(user.is_demo_account)}
            hasLoadError={familyError || dataError}
          />
        ) : (
          <LiabilitiesVaultView
            loans={loans}
            hasLoadError={familyError || dataError}
            onOpenAddLoan={() => setIsAddLoanOpen(true)}
            onRefreshLoans={refreshDashboard}
          />
        )}
      </main>
      </div>

      <MobileNavBar
        currentMode={currentMode}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        unpaidCount={unpaidCount}
        familyOnly={familyOnly}
        members={shownMembers}
        selectedMemberId={selectedMemberId}
        onSelectMember={setSelectedMemberId}
      />

      <AddRadarModal
        isOpen={isAddRadarOpen}
        onClose={() => setIsAddRadarOpen(false)}
        onSuccess={refreshDashboard}
        currentMode={currentMode}
        familyId={activeFamily?.id}
      />

      <AddLoanModal
        isOpen={isAddLoanOpen}
        onClose={() => setIsAddLoanOpen(false)}
        onSuccess={refreshDashboard}
      />

    </div>
  );
}
