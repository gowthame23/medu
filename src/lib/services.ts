export type ServiceCategory =
  | "subscription"
  | "telecom"
  | "utility"
  | "housing"
  | "other";

export interface KnownBillService {
  id: string;
  name: string;
  category: ServiceCategory;
  websiteUrl: string;
  amountVaries: boolean;
  defaultRecurrence: "MONTHLY" | "QUARTERLY" | "YEARLY" | "NONE";
  hint?: string;
}

export const KNOWN_SERVICES: KnownBillService[] = [
  {
    id: "netflix",
    name: "Netflix",
    category: "subscription",
    websiteUrl: "https://www.netflix.com/youraccount",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "prime",
    name: "Amazon Prime",
    category: "subscription",
    websiteUrl: "https://www.amazon.in/prime",
    amountVaries: false,
    defaultRecurrence: "YEARLY",
  },
  {
    id: "apple-music",
    name: "Apple Music",
    category: "subscription",
    websiteUrl: "https://music.apple.com",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "spotify",
    name: "Spotify",
    category: "subscription",
    websiteUrl: "https://www.spotify.com/account",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "youtube-premium",
    name: "YouTube Premium",
    category: "subscription",
    websiteUrl: "https://www.youtube.com/paid_memberships",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "jiofiber",
    name: "JioFiber Wi-Fi",
    category: "telecom",
    websiteUrl: "https://www.jio.com/selfcare/recharge/fiber/",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "airtel-wifi",
    name: "Airtel Wi-Fi",
    category: "telecom",
    websiteUrl: "https://www.airtel.in/broadband-bill-pay",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "act-wifi",
    name: "ACT Fibernet",
    category: "telecom",
    websiteUrl: "https://www.actcorp.in",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "jio-mobile",
    name: "Jio Mobile",
    category: "telecom",
    websiteUrl: "https://www.jio.com/selfcare/recharge/mobility/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "airtel-mobile",
    name: "Airtel Mobile",
    category: "telecom",
    websiteUrl: "https://www.airtel.in/postpaid-bill-payment",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "airtel-prepaid",
    name: "Airtel Prepaid",
    category: "telecom",
    websiteUrl: "https://www.airtel.in/recharge/prepaid/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "vi-prepaid",
    name: "Vi Prepaid",
    category: "telecom",
    websiteUrl: "https://www.myvi.in/prepaid/online-mobile-recharge",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "bsnl-mobile",
    name: "BSNL Mobile",
    category: "telecom",
    websiteUrl: "https://bsnl.co.in/mobile/recharge",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "airtel-dth",
    name: "Airtel DTH",
    category: "telecom",
    websiteUrl: "https://www.airtel.in/dth-recharge",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "dishtv",
    name: "Dish TV DTH",
    category: "telecom",
    websiteUrl: "https://www.dishtv.in/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "hathway",
    name: "Hathway Wi-Fi",
    category: "telecom",
    websiteUrl: "https://www.hathway.com/",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "excitel",
    name: "Excitel Wi-Fi",
    category: "telecom",
    websiteUrl: "https://www.excitel.com/",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "tgspdcl",
    name: "Electricity (Telangana South)",
    category: "utility",
    websiteUrl: "https://www.tgsouthernpower.org/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "tgnpdcl",
    name: "Electricity (Telangana North)",
    category: "utility",
    websiteUrl: "https://www.tgnpdcl.com/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "apspdcl",
    name: "Electricity (Andhra South)",
    category: "utility",
    websiteUrl: "https://www.apspdcl.in/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "apepdcl",
    name: "Electricity (Andhra East)",
    category: "utility",
    websiteUrl: "https://www.apeasternpower.com/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "bescom",
    name: "Electricity (Bengaluru BESCOM)",
    category: "utility",
    websiteUrl: "https://bescom.karnataka.gov.in/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "tneb",
    name: "Electricity (Tamil Nadu)",
    category: "utility",
    websiteUrl: "https://www.tnebnet.org/awp/login",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "mahadiscom",
    name: "Electricity (Maharashtra)",
    category: "utility",
    websiteUrl: "https://wss.mahadiscom.in/wss/wss?uiActionName=getViewPayBill",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "bses",
    name: "Electricity (Delhi BSES)",
    category: "utility",
    websiteUrl: "https://www.bsesdelhi.com/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "kseb",
    name: "Electricity (Kerala KSEB)",
    category: "utility",
    websiteUrl: "https://wss.kseb.in/selfservices/quickpay",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "indane",
    name: "Indane Gas",
    category: "utility",
    websiteUrl: "",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
    hint: "Paste your Indane booking or payment link if you have one.",
  },
  {
    id: "hp-gas",
    name: "HP Gas",
    category: "utility",
    websiteUrl: "https://myhpgas.in/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "bharat-gas",
    name: "Bharat Gas",
    category: "utility",
    websiteUrl: "https://my.ebharatgas.com/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "igl",
    name: "IGL Piped Gas",
    category: "utility",
    websiteUrl: "https://www.iglonline.net/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "mgl",
    name: "Mahanagar Piped Gas",
    category: "utility",
    websiteUrl: "https://www.mahanagargas.com/",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "jiohotstar",
    name: "JioHotstar",
    category: "subscription",
    websiteUrl: "https://www.hotstar.com/in/home",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "sonyliv",
    name: "Sony LIV",
    category: "subscription",
    websiteUrl: "https://www.sonyliv.com/",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "google-one",
    name: "Google One",
    category: "subscription",
    websiteUrl: "https://one.google.com/storage",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "icloud",
    name: "iCloud",
    category: "subscription",
    websiteUrl: "https://www.icloud.com/",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
  },
  {
    id: "lic",
    name: "LIC Premium",
    category: "other",
    websiteUrl: "https://licindia.in/",
    amountVaries: false,
    defaultRecurrence: "YEARLY",
  },
  {
    id: "wifi-other",
    name: "Wi-Fi",
    category: "telecom",
    websiteUrl: "",
    amountVaries: false,
    defaultRecurrence: "MONTHLY",
    hint: "Paste your internet provider's https:// payment link if you have one.",
  },
  {
    id: "mobile-other",
    name: "Mobile",
    category: "telecom",
    websiteUrl: "",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
    hint: "Paste your mobile operator's https:// payment link if you have one.",
  },
  {
    id: "electricity",
    name: "Electricity",
    category: "utility",
    websiteUrl: "",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
    hint: "Electricity boards differ by state. Paste your board's https:// link.",
  },
  {
    id: "gas",
    name: "Gas",
    category: "utility",
    websiteUrl: "",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
    hint: "Paste your piped gas or cylinder provider's https:// link.",
  },
  {
    id: "water",
    name: "Water",
    category: "utility",
    websiteUrl: "",
    amountVaries: true,
    defaultRecurrence: "MONTHLY",
    hint: "Paste your water board's https:// link if they support online pay.",
  },
];

/**
 * Validates and normalizes an optional payment link. Only https:// links with
 * a website name and no embedded credentials are accepted.
 */
export function parseHttpsWebsiteUrl(raw: string): {
  value: string | null;
  error: string | null;
} {
  const s = raw.trim();
  if (!s) return { value: null, error: null };
  if (s.length > 500) {
    return {
      value: null,
      error: "Payment link must be 500 characters or fewer.",
    };
  }
  if (/[\s\u0000-\u001F]/.test(s)) {
    return {
      value: null,
      error: "Payment link cannot contain spaces.",
    };
  }
  if (!s.toLowerCase().startsWith("https://")) {
    return {
      value: null,
      error: "Payment link must start with https://",
    };
  }
  const normalized = `https://${s.slice(8)}`;
  try {
    const parsed = new URL(normalized);
    if (
      parsed.protocol !== "https:" ||
      parsed.username ||
      parsed.password ||
      normalized.slice(8).split("/")[0].includes("@")
    ) {
      return {
        value: null,
        error: "Payment link cannot include a username or password.",
      };
    }
    const host = parsed.hostname;
    if (
      !host ||
      !host.includes(".") ||
      host.startsWith(".") ||
      host.endsWith(".") ||
      host.includes("..")
    ) {
      return {
        value: null,
        error: "Include a website name (for example, netflix.com).",
      };
    }
    return { value: normalized, error: null };
  } catch {
    return {
      value: null,
      error: "Enter a valid https:// payment link.",
    };
  }
}

export function normalizeHttpsUrl(raw?: string | null): string | null {
  if (!raw) return null;
  const res = parseHttpsWebsiteUrl(raw);
  return res.error ? null : res.value;
}
