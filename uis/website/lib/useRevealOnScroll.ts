"use client";

import { useEffect } from "react";

/**
 * Scroll-reveal for elements marked with `.fade-in`.
 *
 * The server HTML is fully visible: nothing is hidden before JavaScript runs,
 * so above-the-fold content (the LCP element) paints on the first frame.
 * After hydration only the elements that start below the fold get
 * `.reveal-pending` (hidden) and are revealed when they enter the viewport.
 * Users who prefer reduced motion get no animation at all.
 */
export function useRevealOnScroll(selector = ".fade-in") {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
            observer.unobserve(entry.target);
          }
        }
      },
      { threshold: 0.1 },
    );

    // Read every position first, then write classes, to avoid layout thrashing.
    const elements = Array.from(document.querySelectorAll<HTMLElement>(selector));
    const belowFold = elements.filter((el) => el.getBoundingClientRect().top >= window.innerHeight);
    for (const el of belowFold) {
      el.classList.add("reveal-pending");
      observer.observe(el);
    }

    return () => observer.disconnect();
  }, [selector]);
}
