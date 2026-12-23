"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { isLoggedIn } from "@/lib/api";

/**
 * Client-side only — there's no server-side session to check (tokens live
 * in localStorage), so this can't prevent the page's initial HTML from
 * rendering before the redirect fires. Acceptable for an internal tool;
 * a public-facing app would want middleware-based redirects instead.
 */
export function useRequireAuth() {
  const router = useRouter();
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/login");
    } else {
      setChecked(true);
    }
  }, [router]);

  return checked;
}
