/**
 * Single-origin API client for Mend FastAPI Backend
 * The access token lives only in memory (never in localStorage or cookies).
 * Refresh token handled via httpOnly cookie with rotation & grace window.
 */

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function setAccessToken(token: string | null) {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

interface RequestOptions extends RequestInit {
  skipAuth?: boolean;
  retryOn401?: boolean;
}

async function authFetch(
  endpoint: string,
  options: RequestOptions = {},
): Promise<Response> {
  const {
    skipAuth = false,
    retryOn401 = true,
    headers: customHeaders,
    ...rest
  } = options;

  const url = endpoint.startsWith("http")
    ? endpoint
    : `${API_BASE}${endpoint.startsWith("/") ? "" : "/"}${endpoint}`;

  const headers = new Headers(customHeaders);
  if (!headers.has("Content-Type") && !(rest.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  if (!skipAuth && inMemoryAccessToken) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  const fetchOptions: RequestInit = {
    ...rest,
    headers,
    credentials: "include", // essential for sending httpOnly refresh cookies
  };

  let res = await fetch(url, fetchOptions);

  if (res.status === 401 && retryOn401 && !skipAuth) {
    // Refresh token once with concurrency mutex
    const newToken = await refreshTokenMutex();
    if (newToken) {
      headers.set("Authorization", `Bearer ${newToken}`);
      res = await fetch(url, { ...fetchOptions, headers });
    } else {
      setAccessToken(null);
      if (
        typeof window !== "undefined" &&
        !window.location.pathname.startsWith("/login")
      ) {
        window.location.replace("/login");
      }
      throw new Error("Session expired. Please log in again.");
    }
  }

  if (!res.ok) {
    let errorDetail = `Request failed with status ${res.status}`;
    try {
      const errJson = await res.json();
      errorDetail = errJson.error?.message || errJson.detail || errorDetail;
    } catch {
      // ignore json parse error
    }
    const err = new Error(errorDetail);
    (err as unknown as { status: number }).status = res.status;
    throw err;
  }

  return res;
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestOptions = {},
): Promise<T> {
  const res = await authFetch(endpoint, options);
  if (res.status === 204) {
    return null as unknown as T;
  }
  return res.json() as Promise<T>;
}

async function fetchBlobUrl(endpoint: string): Promise<string> {
  const res = await authFetch(endpoint, { method: "GET" });
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

/**
 * Mutex for silent token refresh: avoids multiple refresh calls firing concurrently
 */
export async function refreshTokenMutex(): Promise<string | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
      });

      if (!res.ok) {
        setAccessToken(null);
        return null;
      }

      const data = await res.json();
      const newToken = data.access_token || null;
      setAccessToken(newToken);
      return newToken;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

// Data types

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  timezone: string;
  is_active: boolean;
  created_at: string;
  email_verified: boolean;
  has_private_space?: boolean;
  is_demo_account?: boolean;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  type: string;
  title: string;
  message: string;
  related_bill_id?: string | null;
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
}

export interface BillRadarItem {
  id: string;
  user_id?: string | null;
  family_group_id?: string | null;
  created_by_user_id?: string | null;
  title: string;
  amount: string;
  due_date: string;
  consumer_number_masked?: string | null;
  website_url?: string | null;
  amount_varies: boolean;
  category: string;
  bill_status: "UNPAID" | "PAID" | "PAID_UNVERIFIED" | "OVERDUE";
  recurrence_interval: string;
  is_paid: boolean;
  paid_at?: string | null;
  paid_time?: string | null;
  paid_by_user_id?: string | null;
  created_at: string;
  paid_by_display_name?: string | null;
  payment_reference?: string | null;
  proof_reference?: string | null;
  has_proof?: boolean;
}

export interface BillProofMetadata {
  id: string;
  bill_id: string;
  content_type: string;
  file_size: number;
  created_at: string;
}

export type MarkPaidCovers = "ONCE" | "MONTHLY" | "QUARTERLY" | "YEARLY";

export interface MarkPaidPayload {
  amount?: string;
  covers?: MarkPaidCovers;
  next_due_date?: string;
  proof_reference?: string;
  paid_on?: string;
  paid_time?: string;
}

export interface FamilyMarkPaidPayload extends MarkPaidPayload {
  paid_by_user_id?: string | null;
}

export interface FamilyGroup {
  id: string;
  group_name: string;
  timezone: string;
  member_count: number;
  my_role: "ADMIN" | "MEMBER" | null;
  created_at: string;
}

export interface FamilyMember {
  id: string;
  user_id: string;
  display_name: string;
  email: string;
  role: "ADMIN" | "MEMBER";
  joined_at: string;
  is_family_account?: boolean;
  is_demo_account?: boolean;
}

export interface FamilyInvitationItem {
  id: string;
  family_group_id: string;
  email: string;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | string;
  expires_at: string;
  created_at: string;
  invite_token?: string | null;
}

export type LoanDirection = "BORROWED" | "LENT";
export type LateFeeType = "NONE" | "PER_DAY" | "PER_MONTH";

export interface LoanItem {
  id: string;
  loan_name: string;
  principal_amount: string;
  remaining_principal: string | null;
  interest_rate: string;
  tenure_months: number;
  start_date: string;
  monthly_emi: string;
  currency: string;
  created_at: string;
  direction: LoanDirection;
  counterparty_name: string | null;
  due_date: string | null;
  late_fee_type: LateFeeType;
  late_fee_amount: string;
  is_settled: boolean;
  last_payment_date: string | null;
}

// Matches backend DailyCostResponse
export interface DailyCostResponse {
  loan_id: string;
  loan_name: string;
  remaining_principal: string;
  annual_rate: string;
  daily_interest_cost: string;
  currency: string;
}

export interface SettlementPreview {
  loan_id: string;
  due_date: string | null;
  paid_date: string;
  days_late: number;
  principal_due: string;
  late_fee_type: LateFeeType;
  late_fee_amount: string;
  calculated_late_fee: string;
}

export type SettlementMode =
  "ON_TIME" | "CHARGED" | "WAIVED_FULL" | "WAIVED_PARTIAL";

export interface LoanSettlement {
  id: string;
  loan_id: string;
  loan_name: string | null;
  direction: LoanDirection;
  counterparty_name: string | null;
  due_date: string | null;
  paid_date: string;
  days_late: number;
  principal_settled: string;
  calculated_late_fee: string;
  waived_fee: string;
  charged_late_fee: string;
  total_collected: string;
  settlement_mode: SettlementMode;
  note: string | null;
  summary_text: string;
  created_at: string;
}

export interface PrepaymentSimulationResponse {
  original_tenure_months: number;
  new_tenure_months: number;
  months_saved: number;
  interest_saved: string;
  original_total_interest: string;
  new_total_interest: string;
}

// Typed API endpoints

export const api = {
  auth: {
    login: async (email: string, password: string) => {
      const res = await apiClient<{
        access_token: string;
        user_id: string;
        email: string;
        display_name: string;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
        skipAuth: true,
      });
      setAccessToken(res.access_token);
      return res;
    },
    register: async (payload: {
      email: string;
      password: string;
      display_name: string;
      timezone?: string;
    }) => {
      return apiClient<UserProfile>("/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
        skipAuth: true,
      });
    },
    refresh: refreshTokenMutex,
    logout: async () => {
      try {
        await apiClient("/auth/logout", { method: "POST" });
      } finally {
        setAccessToken(null);
      }
    },
    getMe: () => apiClient<UserProfile>("/me"),
  },

  bills: {
    listPersonal: (limit = 50, offset = 0) =>
      apiClient<BillRadarItem[]>(`/bills?limit=${limit}&offset=${offset}`),
    getRadar: (horizonDays = 7) =>
      apiClient<BillRadarItem[]>(`/bills/radar?horizon_days=${horizonDays}`),
    createPersonal: (payload: {
      title: string;
      amount: string;
      due_date: string;
      consumer_number?: string;
      website_url?: string | null;
      amount_varies?: boolean;
      category?: string;
      recurrence_interval?: string;
    }) =>
      apiClient<BillRadarItem>("/bills", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    payPersonal: (id: string, idempotencyKey: string) =>
      apiClient<{
        transaction_id: string;
        status: string;
        payment_reference: string;
      }>(`/bills/${id}/pay`, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
      }),
    updatePersonal: (id: string, payload: BillUpdatePayload) =>
      apiClient<BillRadarItem>(`/bills/${id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    markPersonalPaid: (
      id: string,
      payload?: MarkPaidPayload,
    ) =>
      apiClient<BillRadarItem>(`/bills/${id}/mark-paid`, {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
      }),
    deletePersonal: (id: string) =>
      apiClient<void>(`/bills/${id}`, {
        method: "DELETE",
      }),
    uploadProof: (id: string, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return apiClient<BillProofMetadata>(`/bills/${id}/proof`, {
        method: "POST",
        body: form,
      });
    },
    fetchProofUrl: (id: string) => fetchBlobUrl(`/bills/${id}/proof`),
    deleteProof: (id: string) =>
      apiClient<void>(`/bills/${id}/proof`, { method: "DELETE" }),
  },

  families: {
    list: () => apiClient<FamilyGroup[]>("/families"),
    create: (group_name: string, timezone = "Asia/Kolkata") =>
      apiClient<FamilyGroup>("/families", {
        method: "POST",
        body: JSON.stringify({ group_name, timezone }),
      }),
    listMembers: (familyId: string) =>
      apiClient<FamilyMember[]>(`/families/${familyId}/members`),
    // The server returns the raw token only once, on creation.
    invite: (familyId: string, email: string) =>
      apiClient<FamilyInvitationItem>(
        `/families/${familyId}/invitations`,
        {
          method: "POST",
          body: JSON.stringify({ email }),
        },
      ),
    listInvitations: (familyId: string) =>
      apiClient<FamilyInvitationItem[]>(`/families/${familyId}/invitations`),
    cancelInvitation: (familyId: string, invitationId: string) =>
      apiClient<void>(`/families/${familyId}/invitations/${invitationId}`, {
        method: "DELETE",
      }),
    updateMemberRole: (
      familyId: string,
      userId: string,
      role: "ADMIN" | "MEMBER",
    ) =>
      apiClient<FamilyMember>(`/families/${familyId}/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    removeMember: (familyId: string, userId: string) =>
      apiClient<void>(`/families/${familyId}/members/${userId}`, {
        method: "DELETE",
      }),
    leave: (familyId: string) =>
      apiClient<void>(`/families/${familyId}/leave`, {
        method: "POST",
      }),
    acceptInvite: (token: string) =>
      apiClient<FamilyGroup>("/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token }),
      }),
    listBills: (familyId: string, limit = 50, offset = 0) =>
      apiClient<BillRadarItem[]>(
        `/families/${familyId}/bills?limit=${limit}&offset=${offset}`,
      ),
    getRadar: (familyId: string, horizonDays = 7) =>
      apiClient<BillRadarItem[]>(
        `/families/${familyId}/bills/radar?horizon_days=${horizonDays}`,
      ),
    createBill: (
      familyId: string,
      payload: {
        title: string;
        amount: string;
        due_date: string;
        consumer_number?: string;
        website_url?: string | null;
        amount_varies?: boolean;
        category?: string;
        recurrence_interval?: string;
      },
    ) =>
      apiClient<BillRadarItem>(`/families/${familyId}/bills`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    payBill: (
      familyId: string,
      billId: string,
      idempotencyKey: string,
      paidByUserId?: string,
    ) =>
      apiClient<{
        transaction_id: string;
        status: string;
        payment_reference: string;
      }>(`/families/${familyId}/bills/${billId}/pay`, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({ paid_by_user_id: paidByUserId ?? null }),
      }),
    updateBill: (familyId: string, billId: string, payload: BillUpdatePayload) =>
      apiClient<BillRadarItem>(`/families/${familyId}/bills/${billId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    markBillPaid: (
      familyId: string,
      billId: string,
      payload?: FamilyMarkPaidPayload,
    ) =>
      apiClient<BillRadarItem>(
        `/families/${familyId}/bills/${billId}/mark-paid`,
        {
          method: "POST",
          body: payload ? JSON.stringify(payload) : undefined,
        },
      ),
    deleteBill: (familyId: string, billId: string) =>
      apiClient<void>(`/families/${familyId}/bills/${billId}`, {
        method: "DELETE",
      }),
    uploadBillProof: (familyId: string, billId: string, file: File) => {
      const form = new FormData();
      form.append("file", file);
      return apiClient<BillProofMetadata>(
        `/families/${familyId}/bills/${billId}/proof`,
        {
          method: "POST",
          body: form,
        },
      );
    },
    fetchBillProofUrl: (familyId: string, billId: string) =>
      fetchBlobUrl(`/families/${familyId}/bills/${billId}/proof`),
    deleteBillProof: (familyId: string, billId: string) =>
      apiClient<void>(`/families/${familyId}/bills/${billId}/proof`, {
        method: "DELETE",
      }),
    getPaymentHistory: (familyId: string, limit = 50, offset = 0) =>
      apiClient<
        Array<{
          transaction_id: string;
          bill_id: string;
          bill_title: string;
          amount: string;
          status: string;
          payment_reference: string;
          paid_by_display_name?: string;
          created_at: string;
        }>
      >(`/families/${familyId}/payments?limit=${limit}&offset=${offset}`),
  },

  loans: {
    list: (limit = 50, offset = 0) =>
      apiClient<LoanItem[]>(`/loans?limit=${limit}&offset=${offset}`),
    create: (payload: {
      loan_name: string;
      principal_amount: string;
      interest_rate?: string;
      tenure_months?: number;
      start_date: string;
      direction?: LoanDirection;
      counterparty_name?: string;
      due_date?: string;
      late_fee_type?: LateFeeType;
      late_fee_amount?: string;
    }) =>
      apiClient<LoanItem>("/loans", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    getDailyCost: (id: string) =>
      apiClient<DailyCostResponse>(`/loans/${id}/daily-cost`),
    simulatePrepayment: (
      id: string,
      payload: {
        prepayment_amount: string;
        prepayment_month: number;
        effect?: "REDUCE_TENURE" | "REDUCE_EMI";
      },
    ) =>
      apiClient<PrepaymentSimulationResponse>(
        `/loans/${id}/simulate-prepayment`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      ),
    delete: (id: string) =>
      apiClient<void>(`/loans/${id}`, { method: "DELETE" }),
    settlementPreview: (id: string, paidDate: string) =>
      apiClient<SettlementPreview>(
        `/loans/${id}/settlement-preview?paid_date=${encodeURIComponent(paidDate)}`,
      ),
    getSettlement: (id: string) =>
      apiClient<LoanSettlement>(`/loans/${id}/settlement`),
    // "I paid this month's EMI": the server splits it into principal and interest.
    emiPaid: (id: string, paymentDate: string) =>
      apiClient<{
        principal_paid: string;
        interest_paid: string;
        remaining_balance: string;
      }>(`/loans/${id}/emi-paid`, {
        method: "POST",
        body: JSON.stringify({ payment_date: paymentDate }),
      }),
    settle: (
      id: string,
      payload: { paid_date: string; waived_fee: string; note?: string },
    ) =>
      apiClient<LoanSettlement>(`/loans/${id}/settle`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  },

  verification: {
    sendEmail: () =>
      apiClient<{ status: string; message: string }>(
        "/verification/email/send",
        {
          method: "POST",
        },
      ),
    confirmEmail: (code: string) =>
      apiClient<{ status: string; channel: string }>(
        "/verification/email/confirm",
        {
          method: "POST",
          body: JSON.stringify({ code }),
        },
      ),
    getTestLastCode: () =>
      apiClient<{ code: string; channel: string }>(
        "/verification/test-last-code?channel=email",
      ),
  },

  notifications: {
    list: (limit = 50, offset = 0) =>
      apiClient<NotificationItem[]>(
        `/notifications?limit=${limit}&offset=${offset}`,
      ),
    markRead: (id: string) =>
      apiClient<void>(`/notifications/${id}/read`, { method: "PATCH" }),
    markAllRead: () =>
      apiClient<void>(`/notifications/read-all`, { method: "POST" }),
  },

  user: {
    updateMe: (payload: { display_name?: string; timezone?: string }) =>
      apiClient<UserProfile>("/me", {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
  },
};

export interface BillUpdatePayload {
  title?: string;
  amount?: string;
  due_date?: string;
  website_url?: string | null;
  amount_varies?: boolean;
  category?: string;
  recurrence_interval?: string;
}
