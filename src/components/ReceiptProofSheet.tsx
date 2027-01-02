"use client";

import React, { useEffect, useState } from "react";
import { Loader2, Upload } from "lucide-react";
import { api, BillRadarItem } from "@/lib/api";
import { errorBox } from "@/components/formStyles";
import Sheet from "@/components/Sheet";

const MAX_PROOF_BYTES = 1_048_576;

export function validateReceiptImageFile(file: File): string | null {
  if (file.size === 0) return "Selected file is empty.";
  if (file.size > MAX_PROOF_BYTES) {
    return "Receipt image must be 1 MB or smaller.";
  }
  const lower = file.name.toLowerCase();
  const typeOk = file.type === "image/png" || file.type === "image/jpeg";
  const extOk =
    lower.endsWith(".png") || lower.endsWith(".jpg") || lower.endsWith(".jpeg");
  if (!typeOk && !extOk) {
    return "Choose a JPG or PNG image.";
  }
  return null;
}

interface ReceiptProofSheetProps {
  bill: BillRadarItem | null;
  onClose: () => void;
  isDemoAccount?: boolean;
  onUploaded: () => void;
}

export default function ReceiptProofSheet({
  bill,
  onClose,
  isDemoAccount = false,
  onUploaded,
}: ReceiptProofSheetProps) {
  const [loaded, setLoaded] = useState<{
    key: string;
    url: string | null;
    error: string | null;
  } | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const requestKey =
    bill && bill.has_proof ? `${bill.id}:${reloadTick}` : null;

  useEffect(() => {
    if (!bill || !bill.has_proof || !requestKey) return;
    let active = true;
    let objectUrl: string | null = null;
    const targetBill = bill;
    const key = requestKey;

    async function load() {
      try {
        const url = targetBill.family_group_id
          ? await api.families.fetchBillProofUrl(
              targetBill.family_group_id,
              targetBill.id,
            )
          : await api.bills.fetchProofUrl(targetBill.id);
        objectUrl = url;
        if (active) {
          setLoaded({ key, url, error: null });
        } else {
          URL.revokeObjectURL(url);
        }
      } catch (err) {
        if (active) {
          setLoaded({
            key,
            url: null,
            error:
              err instanceof Error
                ? err.message
                : "Could not load receipt image.",
          });
        }
      }
    }

    load();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [bill, requestKey]);

  if (!bill) return null;

  const loadingImage = Boolean(requestKey && loaded?.key !== requestKey);
  const imageUrl =
    requestKey && loaded?.key === requestKey ? loaded.url : null;
  const error =
    uploadError ??
    (requestKey && loaded?.key === requestKey ? loaded.error : null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const validationErr = validateReceiptImageFile(file);
    if (validationErr) {
      setUploadError(validationErr);
      e.target.value = "";
      return;
    }

    setUploading(true);
    setUploadError(null);
    try {
      if (bill.family_group_id) {
        await api.families.uploadBillProof(bill.family_group_id, bill.id, file);
      } else {
        await api.bills.uploadProof(bill.id, file);
      }
      setReloadTick((t) => t + 1);
      onUploaded();
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Could not upload receipt image.",
      );
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleRemove = async () => {
    if (!confirm("Remove this receipt image?")) return;
    try {
      if (bill.family_group_id) {
        await api.families.deleteBillProof(bill.family_group_id, bill.id);
      } else {
        await api.bills.deleteProof(bill.id);
      }
      onUploaded();
      onClose();
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Could not remove the image.",
      );
    }
  };

  return (
    <Sheet title={`${bill.title} · Receipt`} onClose={onClose}>
      {bill.proof_reference && (
        <div className="p-3 rounded-xl bg-gray-50 text-xs text-gray-700">
          Reference: <span className="font-medium">{bill.proof_reference}</span>
        </div>
      )}

      {error && <div className={errorBox}>{error}</div>}

      {loadingImage ? (
        <div className="py-10 flex items-center justify-center text-gray-500">
          <Loader2 className="w-5 h-5 animate-spin text-emerald-600" />
        </div>
      ) : imageUrl ? (
        <div className="space-y-2">
          <div className="rounded-xl overflow-hidden border border-gray-200 bg-gray-50">
            {/* Authenticated blob URLs are fetched via Bearer auth; next/image does not apply here. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={imageUrl}
              alt={`${bill.title} receipt`}
              className="w-full max-h-96 object-contain"
            />
          </div>
          {!isDemoAccount && (
            <button
              type="button"
              onClick={handleRemove}
              className="text-sm text-rose-600 hover:underline"
            >
              Remove image
            </button>
          )}
        </div>
      ) : (
        <div className="py-6 text-center text-sm text-gray-500 rounded-xl border border-dashed border-gray-200">
          No receipt image saved yet.
        </div>
      )}

      {isDemoAccount ? (
        <div className="text-xs text-gray-500">
          Demo logins cannot upload receipt images.
        </div>
      ) : (
        <label className="flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-emerald-200 bg-emerald-50/70 hover:bg-emerald-50 text-emerald-800 text-sm font-medium cursor-pointer transition">
          {uploading ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Upload className="w-4 h-4" />
          )}
          <span>
            {uploading
              ? "Uploading..."
              : bill.has_proof || imageUrl
                ? "Replace receipt image (JPG/PNG, max 1 MB)"
                : "Upload receipt image (JPG/PNG, max 1 MB)"}
          </span>
          <input
            type="file"
            accept="image/png,image/jpeg,.png,.jpg,.jpeg"
            onChange={handleFileChange}
            disabled={uploading}
            className="sr-only"
          />
        </label>
      )}
    </Sheet>
  );
}
