"use client";

import React, { useState } from "react";
import { UserProfile } from "@/lib/api";
import VerificationModal from "@/components/VerificationModal";

interface VerificationBannerProps {
  user: UserProfile;
  onRefreshUser: () => void;
}

export default function VerificationBanner({
  user,
  onRefreshUser,
}: VerificationBannerProps) {
  const [isOpen, setIsOpen] = useState(false);

  // The public demo cannot send emails, so the banner is hidden there.
  if (user.email_verified || process.env.NEXT_PUBLIC_DEMO_EMAIL) return null;

  return (
    <>
      <div
        data-testid="verification-banner"
        className="mx-4 mt-3 px-3 py-2 rounded-xl bg-amber-50 border border-amber-100 flex items-center justify-between gap-2 text-sm text-amber-900"
      >
        <span>Verify your email to pay bills</span>
        <button
          type="button"
          data-testid="verify-email-banner-btn"
          onClick={() => setIsOpen(true)}
          className="px-3 py-1 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium transition"
        >
          Verify
        </button>
      </div>

      <VerificationModal
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        userEmail={user.email}
        onVerified={onRefreshUser}
      />
    </>
  );
}
