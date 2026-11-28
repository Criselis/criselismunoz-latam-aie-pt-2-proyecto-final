"use client";

import { useRevealOnScroll } from "@/lib/useRevealOnScroll";

/**
 * Client island that runs useRevealOnScroll, so a Server Component page can
 * have the scroll-reveal effect without becoming a Client Component itself.
 */
export function RevealOnScroll() {
  useRevealOnScroll();
  return null;
}
