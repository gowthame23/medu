"use client";

import React, { useState, useEffect } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import Sheet from "@/components/Sheet";
import { primaryButton } from "@/components/formStyles";

interface VerificationModalProps {
  isOpen: boolean;
  onClose: () => void;
  userEmail: string;
  onVerified: () => void;
}

export default function VerificationModal({
  isOpen,
  onClose,
  userEmail,
  onVerified,
}: VerificationModalProps) {
  const [code, setCode] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    let timer: NodeJS.Timeout;
    if (countdown > 0) {
      timer = setTimeout(() => setCountdown((c) => c - 1), 1000);
    }
    return () => clearTimeout(timer);
  }, [countdown]);

  if (!isOpen) return null;

  const handleClose = () => {
    setCode("");
    setError(null);
    setSuccessMessage(null);
    onClose();
  };

  const handleSendCode = async () => {
    if (countdown > 0 || isSending) return;
    setIsSending(true);
    setError(null);
    setSuccessMessage(null);
    try {
      await api.verification.sendEmail();
      setCountdown(60);
      setSuccessMessage("Code sent. Check your email.");
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : "Failed to send code. Please try again.";
      setError(msg);
    } finally {
      setIsSending(false);
    }
  };

  const handleConfirmCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code || code.length !== 6 || isConfirming) return;
    setIsConfirming(true);
    setError(null);
    try {
      await api.verification.confirmEmail(code.trim());
      setSuccessMessage("Email verified");
      setTimeout(() => {
        onVerified();
        onClose();
      }, 800);
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : "Invalid or expired verification code.";
      setError(msg);
    } finally {
      setIsConfirming(false);
    }
  };

  return (
    <Sheet title="Verify your email" onClose={handleClose}>
      <p className="text-sm text-gray-500">{userEmail}</p>

      {error && (
        <div className="p-3 bg-rose-50 text-rose-700 text-sm rounded-xl flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {successMessage && (
        <div className="p-3 bg-emerald-50 text-emerald-800 text-sm rounded-xl flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {successMessage}
        </div>
      )}

      <form onSubmit={handleConfirmCode} className="space-y-4">
        <input
          type="text"
          inputMode="numeric"
          aria-label="6-digit code"
          data-testid="verification-code-input"
          value={code}
          onChange={(e) =>
            setCode(e.target.value.replace(/\D/g, "").slice(0, 6))
          }
          placeholder="123456"
          maxLength={6}
          className="w-full text-center text-2xl tracking-[0.3em] font-semibold py-3 px-4 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-emerald-500/30 focus:border-emerald-500"
        />

        <button
          type="button"
          onClick={handleSendCode}
          disabled={isSending || countdown > 0}
          className="text-sm text-emerald-700 hover:text-emerald-800 font-medium disabled:text-gray-400 transition"
        >
          {isSending
            ? "Sending..."
            : countdown > 0
              ? `Send again in ${countdown}s`
              : "Send code"}
        </button>

        <button
          type="submit"
          data-testid="confirm-verification-btn"
          disabled={code.length !== 6 || isConfirming}
          className={primaryButton}
        >
          {isConfirming && <Loader2 className="w-4 h-4 animate-spin" />}
          Verify
        </button>
      </form>
    </Sheet>
  );
}
