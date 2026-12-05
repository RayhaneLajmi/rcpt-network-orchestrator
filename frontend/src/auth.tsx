import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, get, post, Role, setUnauthorizedHandler, rank, User } from "./api";

interface AuthState {
  user: User | null;
  setupRequired: boolean;
  setupTokenRequired: boolean;
  loading: boolean;
  setUser: (u: User | null) => void;
  logout: () => Promise<void>;
  can: (min: Role) => boolean;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthState>(null as unknown as AuthState);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [setupRequired, setSetupRequired] = useState(false);
  const [setupTokenRequired, setTokenReq] = useState(false);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const st = await get<{ setup_required: boolean; setup_token_required: boolean }>("/auth/status");
      setSetupRequired(st.setup_required);
      setTokenReq(st.setup_token_required);
      if (!st.setup_required) setUser(await get<User>("/auth/me"));
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) console.error(e);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    // Every page load (refresh, new tab, reopening the app) starts signed out: drop any session cookie left
    // from before, so the user must authenticate again. Navigation inside the app does not reload, so it is unaffected.
    (async () => {
      try { await post("/auth/logout"); } catch { /* offline or already signed out */ }
      await refresh();
    })();
  }, [refresh]);

  const logout = async () => { try { await post("/auth/logout"); } finally { setUser(null); } };
  const can = (min: Role) => !!user && rank[user.role] >= rank[min];

  return <Ctx.Provider value={{ user, setupRequired, setupTokenRequired, loading, setUser, logout, can, refresh }}>{children}</Ctx.Provider>;
}
