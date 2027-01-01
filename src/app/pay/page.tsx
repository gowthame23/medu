"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import PayerPicker from "@/components/PayerPicker";
import { api, BillRadarItem, FamilyMember } from "@/lib/api";
import { rupees } from "@/lib/money";
import { listAllFamilyBills, listAllPersonalBills } from "@/lib/bills";

/**
 * Demo payment page. /pay?bill=<id> for a private bill, with &family=<id> for a
 * family bill. No real gateway: the server's sandbox provider confirms it.
 */
function PayScreen() {
  const router = useRouter();
  const params = useSearchParams();
  const billId = params.get("bill");
  const familyId = params.get("family");
  const { user, loading } = useAuth();
  const familyLogin = user?.has_private_space === false;

  const [bill, setBill] = useState<BillRadarItem | null>(null);
  const [payers, setPayers] = useState<FamilyMember[]>([]);
  const [paidBy, setPaidBy] = useState<string | null>(null);
  const [isPaying, setIsPaying] = useState(false);
  const [paymentRef, setPaymentRef] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // One key per visit, so a double tap is one payment.
  const [idempotencyKey] = useState(() =>
    typeof window === "undefined" ? "" : crypto.randomUUID(),
  );

  const back = () => {
    // Read by the home page, so a family bill returns to the family view.
    if (familyId) sessionStorage.setItem("mend_return_to_family", "1");
    router.push("/");
  };

  useEffect(() => {
    if (!loading && !user) router.push("/login");
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    async function load() {
      try {
        // All pages: new bills have the latest due dates, so they come last.
        const bills = familyId
          ? await listAllFamilyBills(familyId)
          : await listAllPersonalBills();
        const found = bills.find((b) => b.id === billId);
        const members =
          familyId && familyLogin
            ? await api.families.listMembers(familyId)
            : [];
        if (!active) return;
        if (!found) setError("Bill not found.");
        setBill(found ?? null);
        setPayers(members.filter((m) => !m.is_family_account));
      } catch (err) {
        if (active)
          setError(
            err instanceof Error ? err.message : "Could not load the bill.",
          );
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [user, familyId, familyLogin, billId]);

  const pay = async () => {
    if (!bill) return;
    setIsPaying(true);
    setError(null);
    try {
      const result = familyId
        ? await api.families.payBill(
            familyId,
            bill.id,
            idempotencyKey,
            paidBy ?? undefined,
          )
        : await api.bills.payPersonal(bill.id, idempotencyKey);
      setPaymentRef(result.payment_reference);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Payment failed. Try again.",
      );
    } finally {
      setIsPaying(false);
    }
  };

  const secondary =
    "w-full py-3 rounded-xl border border-gray-200 text-sm font-medium text-gray-700 hover:bg-gray-50 transition";

  return (
    <div className="flex-1 flex flex-col justify-center px-6 py-10 w-full max-w-md mx-auto">
      <div className="flex items-center justify-center gap-2 text-sm text-gray-500">
        <ShieldCheck className="w-4 h-4 text-emerald-600" />
        <span>Mend demo payment. No real money moves.</span>
      </div>

      <div className="mt-4 p-6 rounded-2xl border border-gray-100 shadow-sm space-y-4">
        {error && (
          <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-xl">
            {error}
          </div>
        )}

        {paymentRef ? (
          <div className="text-center space-y-2">
            <CheckCircle2 className="w-12 h-12 text-emerald-600 mx-auto" />
            <h1 className="text-xl font-semibold">Payment successful</h1>
            <p className="text-sm text-gray-500">
              {bill?.title} · {bill && rupees(bill.amount)}
            </p>
            <p className="text-xs text-gray-500">Ref {paymentRef}</p>
          </div>
        ) : bill?.is_paid ? (
          <p className="text-center text-sm text-gray-600">
            This bill is already paid.
          </p>
        ) : bill ? (
          <>
            <div className="text-center">
              <h1 className="text-sm text-gray-500">{bill.title}</h1>
              <div className="text-3xl font-semibold mt-1">
                {rupees(bill.amount)}
              </div>
              <div className="text-xs text-gray-500 mt-1">
                Due {bill.due_date}
              </div>
            </div>
            {familyLogin && familyId && (
              <PayerPicker
                label="Who is paying?"
                payers={payers}
                selected={paidBy}
                onSelect={setPaidBy}
              />
            )}
            <button
              onClick={pay}
              disabled={isPaying || (familyLogin && !paidBy)}
              className="w-full flex items-center justify-center gap-2 py-3 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-xl transition disabled:opacity-50"
            >
              {isPaying && <Loader2 className="w-4 h-4 animate-spin" />}
              Pay {rupees(bill.amount)}
            </button>
          </>
        ) : (
          !error && (
            <Loader2 className="w-6 h-6 animate-spin text-emerald-600 mx-auto" />
          )
        )}

        <button onClick={back} disabled={isPaying} className={secondary}>
          {paymentRef || bill?.is_paid ? "Back to bills" : "Cancel"}
        </button>
      </div>
    </div>
  );
}

export default function PayPage() {
  return (
    <Suspense>
      <PayScreen />
    </Suspense>
  );
}
