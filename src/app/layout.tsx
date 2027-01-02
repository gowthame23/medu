import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AuthProvider } from "@/context/AuthContext";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Mend — bills and loans in one place",
  description:
    "Track bills, open official payment pages, share household bills with family and keep loans private.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#ffffff",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col items-center bg-emerald-50/60 text-gray-900">
        <div className="w-full max-w-md lg:max-w-none min-h-screen bg-white sm:border-x sm:border-emerald-100 lg:border-0 flex flex-col relative overflow-x-hidden">
          <AuthProvider>{children}</AuthProvider>
        </div>
      </body>
    </html>
  );
}
