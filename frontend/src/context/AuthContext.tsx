import {
  createContext,
  useContext,
  useState,
  useEffect,
  useRef,
  useCallback,
  type ReactNode,
} from "react";

const API_URL = (import.meta.env.VITE_API_URL || "/api").replace(/\/+$/, "");

export type User = {
  id: string;
  full_name: string;
  email: string;
  role: string;
  hospital_id: string | null;
};

type AuthContextType = {
  user: User | null;
  accessToken: string | null;
  isInitializing: boolean;
  setAuth: (token: string, user: User) => void;
  clearAuth: () => void;
  refreshAccessToken: () => Promise<string | null>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeUser(data: unknown): User | null {
  if (!isRecord(data)) return null;

  const id = data.id ?? data._id;

  if (
    (typeof id !== "string" && typeof id !== "number") ||
    typeof data.full_name !== "string" ||
    typeof data.email !== "string" ||
    typeof data.role !== "string"
  ) {
    return null;
  }

  return {
    id: String(id),
    full_name: data.full_name,
    email: data.email,
    role: data.role,
    hospital_id: typeof data.hospital_id === "string" ? data.hospital_id : null,
  };
}

function getStoredUser(): User | null {
  const storedUser = sessionStorage.getItem("current_user");

  if (!storedUser) return null;

  try {
    const parsed: unknown = JSON.parse(storedUser);
    const user = normalizeUser(parsed);

    if (!user) {
      sessionStorage.removeItem("current_user");
    }

    return user;
  } catch {
    sessionStorage.removeItem("current_user");
    return null;
  }
}

function getCsrfToken(): string | null {
  const csrfCookie = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrf_token="));

  if (!csrfCookie) return null;

  try {
    return decodeURIComponent(csrfCookie.slice("csrf_token=".length));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(getStoredUser);

  const [accessToken, setAccessToken] = useState<string | null>(() =>
    sessionStorage.getItem("access_token"),
  );

  const [isInitializing, setIsInitializing] = useState(true);

  const refreshPromise = useRef<Promise<string | null> | null>(null);
  const initialAccessToken = useRef(accessToken);

  const setAuth = useCallback((token: string, userData: User) => {
    sessionStorage.setItem("access_token", token);
    sessionStorage.setItem("current_user", JSON.stringify(userData));

    setAccessToken(token);
    setUser(userData);
    setIsInitializing(false);
  }, []);

  const clearAuth = useCallback(() => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("current_user");

    setAccessToken(null);
    setUser(null);
    setIsInitializing(false);
  }, []);

  const refreshAccessToken = useCallback(async (): Promise<string | null> => {
    if (refreshPromise.current) {
      return refreshPromise.current;
    }

    const refreshOperation = (async (): Promise<string | null> => {
      const csrfToken = getCsrfToken();

      if (!csrfToken) {
        clearAuth();
        return null;
      }

      try {
        const response = await fetch(`${API_URL}/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers: {
            "X-CSRF-Token": csrfToken,
          },
        });

        if (response.status === 401 || response.status === 403) {
          clearAuth();
          return null;
        }

        if (!response.ok) {
          return null;
        }

        const data: unknown = await response.json();

        if (
          !isRecord(data) ||
          typeof data.access_token !== "string" ||
          !data.access_token
        ) {
          return null;
        }

        sessionStorage.setItem("access_token", data.access_token);
        setAccessToken(data.access_token);

        return data.access_token;
      } catch {
        return null;
      }
    })();

    refreshPromise.current = refreshOperation;

    try {
      return await refreshOperation;
    } finally {
      refreshPromise.current = null;
    }
  }, [clearAuth]);

  const logout = useCallback(async (): Promise<void> => {
    const csrfToken = getCsrfToken();

    try {
      if (csrfToken) {
        await fetch(`${API_URL}/auth/logout`, {
          method: "POST",
          credentials: "include",
          headers: {
            "X-CSRF-Token": csrfToken,
          },
        });
      }
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  useEffect(() => {
    let mounted = true;

    const initializeAuth = async () => {
      let token = initialAccessToken.current;

      if (!token) {
        token = await refreshAccessToken();
      }

      if (!mounted) return;

      if (!token) {
        setIsInitializing(false);
        return;
      }

      try {
        let response = await fetch(`${API_URL}/auth/me`, {
          method: "GET",
          credentials: "include",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        if (response.status === 401) {
          token = await refreshAccessToken();

          if (!mounted) return;

          if (token) {
            response = await fetch(`${API_URL}/auth/me`, {
              method: "GET",
              credentials: "include",
              headers: {
                Authorization: `Bearer ${token}`,
              },
            });
          }
        }

        if (!mounted) return;

        if (response.ok) {
          const data: unknown = await response.json();
          const currentUser = normalizeUser(data);

          if (currentUser && mounted) {
            sessionStorage.setItem("current_user", JSON.stringify(currentUser));
            setUser(currentUser);
          } else if (mounted) {
            clearAuth();
          }
        } else if (response.status === 401 || response.status === 403) {
          clearAuth();
        }
      } catch {
        return;
      } finally {
        if (mounted) {
          setIsInitializing(false);
        }
      }
    };

    void initializeAuth();

    return () => {
      mounted = false;
    };
  }, [refreshAccessToken, clearAuth]);

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken,
        isInitializing,
        setAuth,
        clearAuth,
        refreshAccessToken,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }

  return context;
}
