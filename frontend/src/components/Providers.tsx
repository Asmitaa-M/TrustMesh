"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AuthProvider } from "@/lib/auth";
import { FeedbackProvider } from "./ui";

export default function Providers({ children }: { children: React.ReactNode }) {
  const [qc] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false, staleTime: 5_000 } } }));
  return <QueryClientProvider client={qc}><AuthProvider><FeedbackProvider>{children}</FeedbackProvider></AuthProvider></QueryClientProvider>;
}
