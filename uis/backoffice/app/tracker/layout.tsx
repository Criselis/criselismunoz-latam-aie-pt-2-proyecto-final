import type { Metadata } from "next";
import { AuthGuard } from "@/lib/auth-guard";
import { TrackerShell } from "./tracker-shell";

export const metadata: Metadata = {
  title: "Tracker de Talento - Nexova",
  description: "Panel de gestión de candidatos - Nexova Talento",
};

export default function TrackerLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <AuthGuard fallback={<TrackerShell />}>{children}</AuthGuard>;
}
