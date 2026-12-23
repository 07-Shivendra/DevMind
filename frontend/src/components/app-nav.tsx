"use client";

import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  GitCommit,
  LayoutDashboard,
  MessageSquare,
  FolderGit2,
  Network,
  Activity,
  AlertTriangle,
  Settings,
  Shield,
  LogOut,
} from "lucide-react";
import { clearTokens, getCurrentUser, type CurrentUser } from "@/lib/api";

const LINKS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/repositories", label: "Repositories", icon: FolderGit2 },
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/graph", label: "Knowledge Graph", icon: Network },
  { href: "/observability", label: "Observability", icon: Activity },
  { href: "/incidents", label: "Incidents", icon: AlertTriangle },
];

export function AppNav() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<CurrentUser | null>(null);

  useEffect(() => {
    getCurrentUser().then(setUser);
  }, []);

  function handleSignOut() {
    clearTokens();
    router.push("/login");
  }

  return (
    <header className="flex items-center justify-between gap-4 border-b border-ink-800 px-6 py-4">
      <div className="flex items-center gap-8">
        <Link href="/" className="flex items-center gap-2">
          <GitCommit className="text-trace" size={18} />
          <span className="font-display font-bold text-ash-100">DevMind</span>
        </Link>
        <nav className="hidden items-center gap-1 md:flex">
          {LINKS.map((link) => {
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition ${
                  active ? "bg-ink-800 text-ash-100" : "text-ash-500 hover:text-ash-100"
                }`}
              >
                <link.icon size={15} />
                {link.label}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="flex items-center gap-3">
        {user && (user.role === "owner" || user.role === "admin") && (
          <Link
            href="/admin"
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition ${
              pathname === "/admin" ? "bg-ink-800 text-ash-100" : "text-ash-500 hover:text-ash-100"
            }`}
          >
            <Shield size={14} /> Admin
          </Link>
        )}
        <Link
          href="/settings"
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition ${
            pathname === "/settings" ? "bg-ink-800 text-ash-100" : "text-ash-500 hover:text-ash-100"
          }`}
        >
          <Settings size={14} /> Settings
        </Link>
        {user && <span className="hidden text-xs text-ash-700 lg:inline">{user.email}</span>}
        <button
          onClick={handleSignOut}
          className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-ash-500 transition hover:text-ash-100"
        >
          <LogOut size={14} />
        </button>
      </div>
    </header>
  );
}
