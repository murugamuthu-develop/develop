import { useEffect, useState } from "react";
import type { UserRole } from "../types";

export interface SessionUser {
  user_id: string;
  full_name: string;
  role: UserRole;
}

export function useAuth() {
  const [user, setUser] = useState<SessionUser | null>(() => {
    const raw = localStorage.getItem("fesem_user");
    return raw ? (JSON.parse(raw) as SessionUser) : null;
  });

  useEffect(() => {
    const handler = () => {
      const raw = localStorage.getItem("fesem_user");
      setUser(raw ? JSON.parse(raw) : null);
    };
    window.addEventListener("storage", handler);
    return () => window.removeEventListener("storage", handler);
  }, []);

  const signIn = (token: string, u: SessionUser) => {
    localStorage.setItem("fesem_token", token);
    localStorage.setItem("fesem_user", JSON.stringify(u));
    setUser(u);
  };
  const signOut = () => {
    localStorage.removeItem("fesem_token");
    localStorage.removeItem("fesem_user");
    setUser(null);
  };
  return { user, signIn, signOut };
}
