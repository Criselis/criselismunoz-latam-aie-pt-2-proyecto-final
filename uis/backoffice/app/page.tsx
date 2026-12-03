import { redirect } from "next/navigation";

// The public site lives in uis/website; the backoffice entry view is the talent tracker
// (AuthGuard sends unauthenticated users to /login).
export default function BackofficeHome() {
  redirect("/tracker");
}
