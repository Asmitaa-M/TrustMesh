import type { Metadata } from "next";
import "./globals.css";
import Providers from "@/components/Providers";

export const metadata: Metadata = {
  title: "TrustMesh — verifiable identity and permissions for AI agents",
  description: "Verify who an AI agent is, who owns it and what it may do before it acts. Decentralized identity, signed credentials, delegated permissions, human approval and an on-chain audit trail.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><Providers>{children}</Providers></body></html>;
}
