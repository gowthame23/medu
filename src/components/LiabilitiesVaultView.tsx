"use client";

import React, { useState, useEffect } from "react";
import { Plus, Loader2, Trash2, CheckCircle2, Copy, Check } from "lucide-react";
import {
  api,
  LoanItem,
  LoanSettlement,
  DailyCostResponse,
  PrepaymentSimulationResponse,
} from "@/lib/api";
import { toPaise, rupees } from "@/lib/money";
import { localToday } from "@/lib/dates";
import SettleLoanModal from "@/components/SettleLoanModal";

interface LiabilitiesVaultViewProps {
  loans: LoanItem[];
  hasLoadError?: boolean;
  onOpenAddLoan: () => void;
  onRefreshLoans: () => void;
}

/** Whole days from due date to today (0 if not yet due). Display only; the server decides the fee. */
function daysOverdue(dueDate: string | null): number {
  if (!dueDate) return 0;
  const diff = (Date.parse(localToday()) - Date.parse(dueDate)) / 86_400_000;
  return Math.max(0, Math.floor(diff));
}

function lateFeeText(loan: LoanItem): string {
  if (loan.late_fee_type === "PER_DAY")
    return `${rupees(loan.late_fee_amount)} late fee per day`;
  if (loan.late_fee_type === "PER_MONTH")
    return `${rupees(loan.late_fee_amount)} late fee per month`;
  return "No late fee";
}

const card = "p-4 rounded-2xl bg-white border border-gray-100 shadow-sm";

export default function LiabilitiesVaultView({
  loans,
  hasLoadError = false,
  onOpenAddLoan,
  onRefreshLoans,
}: LiabilitiesVaultViewProps) {
  const [selectedLoanId, setSelectedLoanId] = useState<string>("");
  const [dailyCost, setDailyCost] = useState<DailyCostResponse | null>(null);
  const [prepaymentInput, setPrepaymentInput] = useState<string>("50000");
  const [simulation, setSimulation] =
    useState<PrepaymentSimulationResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [simError, setSimError] = useState<string | null>(null);
  const [emiBusy, setEmiBusy] = useState(false);
  const [emiMessage, setEmiMessage] = useState<{
    text: string;
    ok: boolean;
  } | null>(null);
  const [settlingLoan, setSettlingLoan] = useState<LoanItem | null>(null);
  const [settlementState, setSettlementState] = useState<{
    loanId: string;
    data: LoanSettlement | null;
    error: string | null;
  } | null>(null);
  const [copiedLoanId, setCopiedLoanId] = useState<string | null>(null);
  // Kept apart from load errors, so a blocked copy never hides the details.
  const [copyFailedLoanId, setCopyFailedLoanId] = useState<string | null>(null);

  const activeLoanId =
    selectedLoanId && loans.some((l) => l.id === selectedLoanId)
      ? selectedLoanId
      : loans[0]?.id || "";

  const selectedLoan = loans.find((l) => l.id === activeLoanId);
  // Daily interest and the prepayment simulator only make sense for an open loan you owe.
  const isEmiLoan =
    !!selectedLoan &&
    selectedLoan.direction === "BORROWED" &&
    !selectedLoan.is_settled;
  const canMarkPaid =
    !!selectedLoan &&
    !selectedLoan.is_settled &&
    (selectedLoan.direction === "LENT" || !!selectedLoan.due_date);

  useEffect(() => {
    if (!activeLoanId || !isEmiLoan) {
      return;
    }

    let isMounted = true;

    async function loadLoanDetails() {
      setIsLoading(true);
      // The API refuses a prepayment of 0, so only simulate a positive amount.
      const amount = Number(prepaymentInput);
      const wantsSimulation = Number.isFinite(amount) && amount > 0;

      // Load the two independently: a failed simulation must not hide the daily cost.
      const [costResult, simResult] = await Promise.allSettled([
        api.loans.getDailyCost(activeLoanId),
        wantsSimulation
          ? api.loans.simulatePrepayment(activeLoanId, {
              prepayment_amount: prepaymentInput,
              prepayment_month: 1,
            })
          : Promise.resolve(null),
      ]);
      if (!isMounted) return;

      if (costResult.status === "fulfilled") {
        setDailyCost(costResult.value);
      } else {
        console.error("Error loading daily cost:", costResult.reason);
      }
      if (simResult.status === "fulfilled") {
        setSimulation(simResult.value);
        setSimError(null);
      } else {
        // The usual cause: more than what is left on the loan.
        setSimError("That is more than what is left on this loan.");
        // e.g. amount larger than the balance: show nothing instead of old numbers
        setSimulation(null);
        console.error("Error simulating prepayment:", simResult.reason);
      }
      setIsLoading(false);
    }

    loadLoanDetails();

    return () => {
      isMounted = false;
    };
    // remaining_principal is a dependency so the numbers reload after an EMI is recorded.
  }, [
    activeLoanId,
    prepaymentInput,
    isEmiLoan,
    selectedLoan?.remaining_principal,
  ]);

  const isSettledLoan = Boolean(selectedLoan?.is_settled);
  const currentSettlement =
    isSettledLoan && settlementState?.loanId === activeLoanId
      ? settlementState
      : null;
  const settlementLoading = isSettledLoan && currentSettlement === null;
  const settlement = currentSettlement?.data ?? null;
  const settlementError = currentSettlement?.error ?? null;
  const copiedSummary = copiedLoanId === activeLoanId;

  useEffect(() => {
    if (!activeLoanId || !isSettledLoan) return;

    let active = true;
    api.loans
      .getSettlement(activeLoanId)
      .then((data) => {
        if (active) setSettlementState({ loanId: activeLoanId, data, error: null });
      })
      .catch((err) => {
        if (active) {
          setSettlementState({
            loanId: activeLoanId,
            data: null,
            error:
              err instanceof Error
                ? err.message
                : "Could not load settlement details.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [activeLoanId, isSettledLoan]);

  const handleCopySummary = async () => {
    if (!settlement) return;
    setCopyFailedLoanId(null);
    try {
      await navigator.clipboard.writeText(settlement.summary_text);
      setCopiedLoanId(activeLoanId);
      setTimeout(
        () => setCopiedLoanId((id) => (id === activeLoanId ? null : id)),
        1500,
      );
    } catch {
      setCopyFailedLoanId(activeLoanId);
    }
  };

  const emiDoneThisMonth =
    !!selectedLoan?.last_payment_date &&
    selectedLoan.last_payment_date.slice(0, 7) === localToday().slice(0, 7);

  const handleEmiPaid = async (loan: LoanItem) => {
    if (!confirm(`Record this month's EMI of ${rupees(loan.monthly_emi)}?`))
      return;
    setEmiBusy(true);
    setEmiMessage(null);
    try {
      const res = await api.loans.emiPaid(loan.id, localToday());
      setEmiMessage({
        text: `Saved: ${rupees(res.principal_paid)} off the loan, ${rupees(res.interest_paid)} interest`,
        ok: true,
      });
      onRefreshLoans();
    } catch (err) {
      setEmiMessage({
        text: err instanceof Error ? err.message : "Could not record the EMI.",
        ok: false,
      });
    } finally {
      setEmiBusy(false);
    }
  };

  const handleDeleteLoan = async (loanId: string) => {
    if (!confirm("Delete this loan?")) return;
    try {
      await api.loans.delete(loanId);
      onRefreshLoans();
    } catch (err) {
      console.error("Failed to delete loan:", err);
    }
  };

  const deleteButton = (loanId: string) => (
    <button
      onClick={() => handleDeleteLoan(loanId)}
      className="p-2 text-gray-300 hover:text-rose-600 rounded-lg transition"
      title="Delete loan"
      aria-label="Delete loan"
    >
      <Trash2 className="w-4 h-4" />
    </button>
  );

  return (
    <div className="space-y-4 px-4 pt-4 pb-24">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">My loans</h2>
        <button
          onClick={onOpenAddLoan}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium transition"
        >
          <Plus className="w-4 h-4" />
          Add loan
        </button>
      </div>
      <p className="text-xs text-gray-500 -mt-2">Only you can see these.</p>

      {loans.length === 0 ? (
        hasLoadError ? null : (
          <div className={`${card} py-10 text-center text-sm text-gray-500`}>
            No loans yet
          </div>
        )
      ) : (
        <>
          <div className="flex items-center gap-2 overflow-x-auto pb-1">
            {loans.map((loan) => (
              <button
                key={loan.id}
                onClick={() => {
                  setSelectedLoanId(loan.id);
                  setEmiMessage(null);
                }}
                className={`px-3 py-1.5 rounded-full text-sm shrink-0 transition ${
                  activeLoanId === loan.id
                    ? "bg-emerald-600 text-white"
                    : "bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                }`}
              >
                {loan.loan_name}
                {loan.is_settled && " ✓"}
              </button>
            ))}
          </div>

          {selectedLoan && selectedLoan.is_settled && (
            <div className={`${card} space-y-3`} data-testid="settled-loan-card">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-1.5 text-emerald-700 font-semibold">
                    <CheckCircle2 className="w-4 h-4" />
                    Paid back
                  </div>
                  <p className="text-sm text-gray-500 mt-0.5">
                    {selectedLoan.loan_name}
                    {selectedLoan.counterparty_name
                      ? ` · ${selectedLoan.counterparty_name}`
                      : ""}
                  </p>
                </div>
                {deleteButton(selectedLoan.id)}
              </div>

              {settlementLoading ? (
                <div className="py-4 flex justify-center">
                  <Loader2 className="w-5 h-5 animate-spin text-gray-400" />
                </div>
              ) : settlementError ? (
                <p className="text-sm text-rose-700">{settlementError}</p>
              ) : settlement ? (
                <div className="space-y-3">
                  <div className="text-xs text-gray-500">
                    Paid on {settlement.paid_date} ·{" "}
                    {settlement.days_late > 0
                      ? `${settlement.days_late} days late`
                      : "On time"}
                  </div>

                  <div className="p-3 bg-gray-50 rounded-xl space-y-1 text-sm">
                    <div className="flex justify-between">
                      <span>Amount</span>
                      <span className="font-medium">
                        {rupees(settlement.principal_settled)}
                      </span>
                    </div>
                    {toPaise(settlement.calculated_late_fee) > 0 && (
                      <div className="flex justify-between text-rose-700">
                        <span>Late fee</span>
                        <span>{rupees(settlement.calculated_late_fee)}</span>
                      </div>
                    )}
                    {toPaise(settlement.waived_fee) > 0 && (
                      <div className="flex justify-between text-emerald-700">
                        <span>Waived (reduced)</span>
                        <span>-{rupees(settlement.waived_fee)}</span>
                      </div>
                    )}
                    <div className="flex justify-between font-semibold pt-1 border-t border-gray-200/70">
                      <span>Total paid</span>
                      <span>{rupees(settlement.total_collected)}</span>
                    </div>
                  </div>

                  <div className="p-3 bg-emerald-50/60 rounded-xl text-sm text-gray-800 select-all">
                    {settlement.summary_text}
                  </div>

                  {settlement.note && (
                    <p className="text-sm text-gray-600">
                      Note: {settlement.note}
                    </p>
                  )}

                  {copyFailedLoanId === activeLoanId && (
                    <p className="text-sm text-rose-700">
                      Copy failed. Select the text above and copy it.
                    </p>
                  )}

                  <button
                    type="button"
                    onClick={handleCopySummary}
                    className="w-full flex items-center justify-center gap-2 py-2.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 rounded-xl text-sm font-medium transition"
                  >
                    {copiedSummary ? (
                      <Check className="w-4 h-4" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                    {copiedSummary ? "Copied" : "Copy summary"}
                  </button>
                </div>
              ) : null}
            </div>
          )}

          {selectedLoan && canMarkPaid && (
            <div className={`${card} space-y-3`}>
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-sm text-gray-500">
                    {selectedLoan.direction === "LENT"
                      ? `${selectedLoan.counterparty_name} owes you`
                      : "You owe"}
                  </div>
                  <div className="text-3xl font-semibold mt-0.5">
                    {rupees(
                      selectedLoan.remaining_principal ??
                        selectedLoan.principal_amount,
                    )}
                  </div>
                  <div className="text-sm text-gray-500 mt-1">
                    Due {selectedLoan.due_date} · {lateFeeText(selectedLoan)}
                  </div>
                  {daysOverdue(selectedLoan.due_date) > 0 && (
                    <div className="mt-1.5 inline-block text-xs font-medium px-2 py-0.5 rounded-full bg-rose-50 text-rose-700">
                      {daysOverdue(selectedLoan.due_date)} days late
                    </div>
                  )}
                </div>
                {deleteButton(selectedLoan.id)}
              </div>
              <button
                onClick={() => setSettlingLoan(selectedLoan)}
                className="w-full py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-xl transition"
              >
                Mark paid
              </button>
            </div>
          )}

          {isEmiLoan && selectedLoan && !canMarkPaid && (
            <div className={`${card} space-y-3`}>
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-sm text-gray-500">Still to pay</div>
                  <div className="text-3xl font-semibold mt-0.5">
                    {rupees(
                      dailyCost?.remaining_principal ??
                        selectedLoan.remaining_principal ??
                        selectedLoan.principal_amount,
                    )}
                  </div>
                  <div className="text-sm text-gray-500 mt-1">
                    EMI {rupees(selectedLoan.monthly_emi)} ·{" "}
                    {Number(selectedLoan.interest_rate)}% a year
                  </div>
                  {dailyCost && (
                    <div className="text-sm text-emerald-700 font-medium mt-2">
                      {rupees(dailyCost.daily_interest_cost)} interest per day
                    </div>
                  )}
                </div>
                {deleteButton(selectedLoan.id)}
              </div>
              {emiDoneThisMonth ? (
                <div className="w-full py-2.5 text-center text-sm font-medium text-emerald-700 bg-emerald-50 rounded-xl">
                  This month&apos;s EMI is paid ✓
                </div>
              ) : (
                <button
                  onClick={() => handleEmiPaid(selectedLoan)}
                  disabled={emiBusy}
                  className="w-full py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-xl transition disabled:opacity-50"
                >
                  I paid this month&apos;s EMI
                </button>
              )}
              {emiMessage && (
                <p
                  className={`text-sm ${emiMessage.ok ? "text-emerald-700" : "text-rose-700"}`}
                  data-testid="emi-message"
                >
                  {emiMessage.text}
                </p>
              )}
            </div>
          )}

          {isEmiLoan && (
            <div className={`${card} space-y-3`}>
              <h3 className="font-semibold">What if I pay extra now?</h3>
              <label className="block">
                <span className="text-sm text-gray-600">Extra amount (₹)</span>
                <input
                  type="number"
                  step="5000"
                  min="1000"
                  value={prepaymentInput}
                  onChange={(e) => setPrepaymentInput(e.target.value)}
                  className="mt-1 w-full px-3 py-2 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/30 focus:border-emerald-500"
                />
              </label>

              {isLoading ? (
                <div className="py-4 flex justify-center">
                  <Loader2 className="w-5 h-5 animate-spin text-gray-400" />
                </div>
              ) : simError ? (
                <p className="text-sm text-rose-700">{simError}</p>
              ) : simulation ? (
                <div className="grid grid-cols-2 gap-2">
                  <div className="p-3 bg-emerald-50 rounded-xl">
                    <div className="text-xs text-emerald-800">
                      Interest saved
                    </div>
                    <div className="text-lg font-semibold text-emerald-900">
                      {rupees(simulation.interest_saved)}
                    </div>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-xl">
                    <div className="text-xs text-gray-600">Months saved</div>
                    <div className="text-lg font-semibold">
                      {simulation.months_saved}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </>
      )}

      {settlingLoan && (
        <SettleLoanModal
          loan={settlingLoan}
          onClose={() => setSettlingLoan(null)}
          onSettled={onRefreshLoans}
        />
      )}
    </div>
  );
}
