"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import MobileHeader from "@/components/MobileHeader";
import MobileNavBar from "@/components/MobileNavBar";
import DashboardView from "@/components/DashboardView";
import LiabilitiesVaultView from "@/components/LiabilitiesVaultView";
import AddRadarModal from "@/components/AddRadarModal";
import AddLoanModal from "@/components/AddLoanModal";
import UPIIntentModal from "@/components/UPIIntentModal";
import VerificationBanner from "@/components/VerificationBanner";
import OverdueBanner from "@/components/OverdueBanner";
import FamilyPanel from "@/components/FamilyPanel";
import {
  api,
  BillRadarItem,
  LoanItem,
  FamilyGroup,
  FamilyMember,
} from "@/lib/api";
import { Loader2 } from "lucide-react";

const INVITE_KEY = "mend_pending_invite";
const REFRESH_MS = 15_000;

/** Every bill of a family, page by page, so the totals include all of them. */
async function listAllFamilyBills(familyId: string) {
  const bills: BillRadarItem[] = [];
  for (;;) {
    const page = await api.families.listBills(familyId, 200, bills.length);
    bills.push(...page);
    if (page.length < 200) return bills;
  }
}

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
  const [selectedMode, setCurrentMode] = useState<"individual" | "family">(
    "individual",
  );
  // The family's main account has no private space, so it is always in family mode.
  const familyOnly = user?.has_private_space === false;
  const currentMode = familyOnly ? "family" : selectedMode;
  const [activeTab, setActiveTab] = useState<"dashboard" | "vault">(
    "dashboard",
  );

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
  // With a family login, it alone records offline payments and it cannot pay
  // online, so every payment has one known payer.
  const hasFamilyLogin =
    currentMode === "family" && members.some((m) => m.is_family_account);
  const selectedMember =
    shownMembers.find((m) => m.user_id === selectedMemberId) || null;
  const [inviteMessage, setInviteMessage] = useState<{
    text: string;
    ok: boolean;
  } | null>(null);

  const [upcomingBills, setUpcomingBills] = useState<BillRadarItem[]>([]);
  const [allBills, setAllBills] = useState<BillRadarItem[]>([]);
  const [loans, setLoans] = useState<LoanItem[]>([]);

  const [isAddRadarOpen, setIsAddRadarOpen] = useState<boolean>(false);
  const [isAddLoanOpen, setIsAddLoanOpen] = useState<boolean>(false);
  const [selectedUPIBill, setSelectedUPIBill] = useState<BillRadarItem | null>(
    null,
  );
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);

  // Called when switching Me/Family or family: drop the old view's bills at once,
  // so they never show under the other view's heading while the new ones load.
  const clearBills = () => {
    setUpcomingBills([]);
    setAllBills([]);
    setMembers([]);
    setSelectedMemberId(null);
  };

  const refreshDashboard = useCallback(() => {
    setRefreshTrigger((prev) => prev + 1);
  }, []);

  useEffect(() => {
    takeInviteFromUrl();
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
        if (groups.length === 0) {
          groups = [
            await api.families.create(`${user?.display_name || "My"}'s family`),
          ];
        }
        if (!isMounted) return;
        setFamilyGroups(groups);
        if (joinedId) {
          setActiveFamilyId(joinedId);
          setCurrentMode("family");
          setActiveTab("dashboard");
        }
      } catch {
        if (isMounted) setFamilyGroups([]);
      }
    }

    loadFamilies();

    return () => {
      isMounted = false;
    };
  }, [user]);

  // Personal and family data are loaded separately; loans are never loaded in family mode.
  useEffect(() => {
    if (!user) return;
    let isMounted = true;

    async function loadData() {
      try {
        if (currentMode === "individual") {
          const [soon, all, loanData] = await Promise.all([
            api.bills.getRadar(7),
            api.bills.listPersonal(),
            api.loans.list(),
          ]);
          if (isMounted) {
            setUpcomingBills(soon);
            setAllBills(all);
            setLoans(loanData);
          }
        } else {
          if (isMounted) setLoans([]);
          if (activeFamily) {
            const [soon, all, people] = await Promise.all([
              api.families.getRadar(activeFamily.id, 7),
              listAllFamilyBills(activeFamily.id),
              api.families.listMembers(activeFamily.id),
            ]);
            if (isMounted) {
              setUpcomingBills(soon);
              setAllBills(all);
              setMembers(people);
            }
          } else if (isMounted) {
            setUpcomingBills([]);
            setAllBills([]);
          }
        }
      } catch (err) {
        console.error("Dashboard refresh error:", err);
      }
    }

    loadData();

    return () => {
      isMounted = false;
    };
  }, [user, currentMode, activeFamily, refreshTrigger]);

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
          if (mode === "family") setActiveTab("dashboard");
        }}
        user={user}
        familyOnly={familyOnly}
        onLogout={logout}
      />

      <div className="flex-1 flex flex-col w-full lg:max-w-4xl lg:mx-auto lg:py-4">
      <VerificationBanner user={user} onRefreshUser={refreshUser} />
      <OverdueBanner refreshTrigger={refreshTrigger} />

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

      {currentMode === "family" && activeFamily && (
        <FamilyPanel
          key={activeFamily.id}
          family={activeFamily}
          members={shownMembers}
          selectedMemberId={selectedMemberId}
          onSelectMember={setSelectedMemberId}
        />
      )}

      <main className="flex-1">
        {activeTab === "dashboard" || currentMode === "family" ? (
          <DashboardView
            currentMode={currentMode}
            upcomingBills={upcomingBills}
            allBills={allBills}
            onOpenAddRadar={() => setIsAddRadarOpen(true)}
            onOpenUPIIntentModal={(bill) => setSelectedUPIBill(bill)}
            onRefreshDashboard={refreshDashboard}
            familyId={activeFamily?.id}
            paidBy={selectedMember}
            canPayOnline={!familyOnly}
            canMarkPaid={!hasFamilyLogin || familyOnly}
            payers={familyOnly ? shownMembers : undefined}
          />
        ) : (
          <LiabilitiesVaultView
            loans={loans}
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

      {selectedUPIBill && (
        <UPIIntentModal
          key={selectedUPIBill.id}
          bill={selectedUPIBill}
          isOpen
          onClose={() => setSelectedUPIBill(null)}
          onPaymentReconciled={refreshDashboard}
          currentMode={currentMode}
          familyId={activeFamily?.id}
        />
      )}
    </div>
  );
}
