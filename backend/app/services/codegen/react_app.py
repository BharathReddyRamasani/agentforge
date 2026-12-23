"""Frontend Agent codegen: generates a REAL React 18 + Vite + TypeScript + Tailwind
application (dynamic SPA consuming the generated FastAPI backend). Materialized into
the project workspace, built with Vite during engineering, and served as the live
full-scale application preview.

React engineering principles applied: component composition, hooks-based state,
context for auth, protected routing, typed API layer, reusable UI primitives."""

import json

from app.services.codegen.entities import normalize_entities


def _label(name: str) -> str:
    return "".join(" " + c if c.isupper() else c for c in name).strip()


def _pkg_name(app_name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in app_name.lower()).strip("-") or "generated-app"


def _entity_configs(entities: list[dict]) -> list[dict]:
    """Public entity config consumed by the generic EntityPage (fields are user-editable)."""
    out = []
    for e in entities:
        if e["name"] == "User":
            continue
        fields = []
        for fname, ftype in e.get("fields", []):
            is_key = fname in e.get("unique_keys", [])
            if fname in ("password_hash", "password", "id") or (fname.endswith("_id") and not is_key):
                continue
            ui_type = {"integer": "number", "float": "number", "date": "date", "datetime": "date", "text": "textarea", "boolean": "text"}.get(ftype, "text")
            fields.append({"name": fname, "label": _label(fname) or fname.title(), "type": "text" if is_key else ui_type})
        out.append(
            {
                "key": e["name"].lower(),
                "plural": (e.get("table") or e["name"].lower() + "s"),
                "label": _label(e["name"]) or e["name"],
                "fields": fields,
            }
        )
    return out


def _needs_charts(entities: list[dict]) -> bool:
    """Return True when the domain is chart/analytics-heavy (AI/ML, Finance, CRM, HR analytics)."""
    chart_names = {"trainingrun", "modelversion", "experiment", "dataset", "invoice", "expense",
                   "budget", "transaction", "deal", "metric", "report"}
    for e in entities:
        if e.get("name", "").lower() in chart_names:
            return True
    return False


def generate_package_json(entities: list[dict], app_name: str) -> str:
    deps: dict = {
        "react": "^18.3.1",
        "react-dom": "^18.3.1",
        "react-router-dom": "^6.28.0",
        "lucide-react": "^0.469.0",
    }
    dev_deps: dict = {
        "@types/react": "^18.3.12",
        "@types/react-dom": "^18.3.1",
        "@vitejs/plugin-react": "^4.3.4",
        "autoprefixer": "^10.4.20",
        "postcss": "^8.4.49",
        "tailwindcss": "^3.4.17",
        "typescript": "^5.6.3",
        "vite": "^5.4.11",
    }
    # Add recharts for analytics-heavy domains (AI/ML, Finance, CRM)
    if _needs_charts(entities):
        deps["recharts"] = "^2.12.7"
    pkg = {
        "name": _pkg_name(app_name),
        "private": True,
        "version": "1.0.0",
        "type": "module",
        "scripts": {"dev": "vite", "build": "vite build", "preview": "vite preview"},
        "dependencies": deps,
        "devDependencies": dev_deps,
    }
    return json.dumps(pkg, indent=2) + "\n"


def generate_vite_config() -> str:
    return """import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // The packaged FastAPI server mounts the SPA at /, including on deep-link reloads.
  base: "/",
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://localhost:8001", changeOrigin: true } },
  },
  build: { outDir: "dist", sourcemap: false, rollupOptions: {output: {inlineDynamicImports: true}} },
});
"""


def generate_tsconfig() -> str:
    return json.dumps(
        {
            "compilerOptions": {
                "target": "ES2020",
                "lib": ["ES2020", "DOM", "DOM.Iterable"],
                "module": "ESNext",
                "skipLibCheck": True,
                "moduleResolution": "bundler",
                "resolveJsonModule": True,
                "isolatedModules": True,
                "noEmit": True,
                "jsx": "react-jsx",
                "strict": True,
            },
            "include": ["src"],
        },
        indent=2,
    ) + "\n"


def generate_tailwind_config() -> str:
    return """/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: { fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] } } },
  plugins: [],
};
"""


def generate_postcss_config() -> str:
    return """export default {
  plugins: { tailwindcss: {}, autoprefixer: {} },
};
"""


def generate_index_html(app_name: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{app_name}</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
"""


def generate_main_tsx(ui=None) -> str:
    import json
    public = sorted({e["start_path"] for e in (ui or {}).get("entries", []) if e["session"] == "anonymous"})
    return """import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, MemoryRouter, Navigate, useLocation } from "react-router-dom";
import App from "./App";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AccountLogin from "./pages/Login";
import AccountSignup from "./pages/Register";
import "./index.css";

const publicPaths: string[] = __PUBLIC_PATHS__;
function SessionGate() {
  const { pathname } = useLocation();
  const { user, loading } = useAuth();
  const path = pathname.replace(/\\/+$/, "") || "/";
  if (loading) return <p role="status">Checking session...</p>;
  if (path === "/login") return <AccountLogin />;
  if (path === "/register") return <AccountSignup />;
  if (!user && !publicPaths.includes(path)) return <Navigate to="/login" replace />;
  return <App />;
}

const Router = (window as any).__AGENTFORGE_PREVIEW__ ? MemoryRouter : BrowserRouter;
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Router>
      <AuthProvider>
        <SessionGate />
      </AuthProvider>
    </Router>
  </React.StrictMode>
);
""".replace("__PUBLIC_PATHS__", json.dumps(public))


def _sanitize_hex(value: str, fallback: str) -> str:
    import re

    return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback


def generate_index_css(theme: dict | None = None) -> str:
    theme = theme or {}
    brand = _sanitize_hex(theme.get("primary_color", ""), "#4f46e5")
    brand_dark = _sanitize_hex(theme.get("accent_color", ""), "#312e81")
    return f""":root {{
  --brand: {brand};
  --brand-dark: {brand_dark};
}}

@tailwind base;
@tailwind components;
@tailwind utilities;

body {{
  @apply bg-slate-50 text-slate-900 antialiased;
}}

/* Brand identity derived from the approved prototype theme */
.brand-gradient {{
  background-image: linear-gradient(135deg, var(--brand), var(--brand-dark));
}}
.brand-bg {{
  background-color: var(--brand);
}}
.brand-text {{
  color: var(--brand);
}}
.btn-brand {{
  background-color: var(--brand);
  color: #fff;
}}
.btn-brand:hover {{
  filter: brightness(0.92);
}}

::-webkit-scrollbar {{
  width: 8px;
  height: 8px;
}}
::-webkit-scrollbar-thumb {{
  @apply bg-slate-300 rounded-full;
}}

@keyframes fadeUp {{
  from {{
    opacity: 0;
    transform: translateY(6px);
  }}
  to {{
    opacity: 1;
    transform: none;
  }}
}}

.animate-fade-up {{
  animation: fadeUp 0.3s ease both;
}}
"""


def generate_config_ts() -> str:
    return """// Base URL of the generated backend API.
// Same-origin when the built app is served by the backend; override for dev deployments.
export const API_BASE: string = (window as any).__API_BASE__ ?? "";
"""


def generate_types_ts(entities: list[dict]) -> str:
    configs = _entity_configs(entities)
    return f"""export type FieldType = "text" | "number" | "date" | "textarea";

export interface EntityField {{
  name: string;
  label: string;
  type: FieldType;
}}

export interface EntityConfig {{
  key: string;
  plural: string;
  label: string;
  fields: EntityField[];
}}

export type Row = Record<string, any>;

export const ENTITIES: EntityConfig[] = {json.dumps(configs, indent=2)};

export function entityByKey(key: string | undefined): EntityConfig | undefined {{
  return ENTITIES.find((e) => e.key === key);
}}
"""


def generate_api_client_ts() -> str:
    return """import { API_BASE } from "../config";
import type { Row } from "../entities";

const TOKEN_KEY = "app_token";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? "";
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json", ...((options.headers as any) ?? {}) };
  const token = getToken();
  const account = ["/api/auth/login", "/api/auth/register"].includes(path.split("?")[0]);
  if (token && !account) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && !account) {
    if (token === getToken()) {
      setToken(null);
      window.dispatchEvent(new Event("app:sign-in-required"));
    }
    throw new ApiError(401, "Please sign in to continue.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map(issue => [Array.isArray(issue?.loc) ? issue.loc.slice(1).join(".") : "", issue?.msg].filter(Boolean).join(": ")).join("; ")
      : typeof detail === "string" ? detail : "";
    throw new ApiError(res.status, message || `Request failed (${res.status})`);
  }
  return data as T;
}

export const api = {
  fetch: apiFetch,
  register: (name: string, email: string, password: string, role?: string) =>
    apiFetch<{ id: number }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(role ? { name, email, password, role } : { name, email, password }),
    }),
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: { id: number; email: string; name: string; role?: string } }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => apiFetch<{ id: number; email: string; name: string; role?: string }>("/api/auth/me"),
  list: <T = any>(plural: string) => apiFetch<T[]>(`/api/${plural}`),
  create: <T = any>(plural: string, body: any) => apiFetch<T>(`/api/${plural}`, { method: "POST", body: JSON.stringify(body) }),
  update: <T = any>(plural: string, id: number, body: any) =>
    apiFetch<T>(`/api/${plural}/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  remove: (plural: string, id: number) => apiFetch<void>(`/api/${plural}/${id}`, { method: "DELETE" }),
};
"""


def generate_auth_context_tsx() -> str:
    return """import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, getToken, setToken } from "../api/client";

interface AuthUser {
  id: number;
  email: string;
  name: string;
  role?: string;
}

interface AuthState {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string, role?: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState>(null as any);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const navigate = useNavigate();
  useEffect(() => {
    const expire = () => {
      setUser(null);
      setLoading(false);
      navigate("/login", { replace: true });
    };
    const sync = (e: StorageEvent) => {
      if (e.key === "app_token" || e.key === null) {
        if (!getToken()) expire();
        else window.location.reload();
      }
    };
    window.addEventListener("app:sign-in-required", expire);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("app:sign-in-required", expire);
      window.removeEventListener("storage", sync);
    };
  }, [navigate]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    let active = true;
    api.me()
      .then(u => { if (active && token === getToken()) setUser(u); })
      .catch(() => { if (active && token === getToken()) setUser(null); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password);
    setToken(res.access_token);
    setUser(res.user);
  }, []);

  const register = useCallback(async (name: string, email: string, password: string, role?: string) => {
    await api.register(name, email, password, role);
    const res = await api.login(email, password);
    setToken(res.access_token);
    setUser(res.user);
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, register, logout }), [user, loading, login, register, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  return useContext(AuthContext);
}
"""


def generate_ui_tsx() -> str:
    return """import { X } from "lucide-react";
import { useEffect } from "react";

export function Button({ children, variant = "primary", size = "md", className = "", ...props }: {
  children: React.ReactNode;
  variant?: "primary" | "outline" | "danger" | "ghost" | "secondary";
  size?: "sm" | "md" | "lg";
  className?: string;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const styles = {
    primary: "bg-indigo-600 text-white hover:bg-indigo-700 shadow-sm",
    secondary: "bg-slate-100 text-slate-800 hover:bg-slate-200",
    outline: "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50",
    danger: "bg-red-50 text-red-600 border border-red-200 hover:bg-red-100",
    ghost: "text-slate-500 hover:bg-slate-100",
  }[variant];
  const sizes = {
    sm: "px-3 py-1.5 text-xs",
    md: "px-4 py-2 text-sm",
    lg: "px-5 py-2.5 text-base",
  }[size];
  return (
    <button className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${sizes} ${styles} ${className}`} {...props}>
      {children}
    </button>
  );
}

export function Card({ children, className = "", ...props }: {
  children: React.ReactNode;
  className?: string;
} & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`} {...props}>{children}</div>;
}

export function StatCard({ label, value, tint = "indigo", className = "", ...props }: {
  label: string;
  value: string | number;
  tint?: string;
  className?: string;
} & React.HTMLAttributes<HTMLDivElement>) {
  const tints: Record<string, string> = {
    indigo: "from-indigo-500 to-indigo-700",
    emerald: "from-emerald-500 to-emerald-700",
    amber: "from-amber-500 to-amber-600",
    sky: "from-sky-500 to-sky-700",
  };
  return (
    <Card className={`p-5 ${className}`} {...props}>
      <div className={`inline-flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br ${tints[tint] ?? tints.indigo} text-sm font-bold text-white`}>
        {String(value).slice(0, 2)}
      </div>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
      <p className="text-sm text-slate-500">{label}</p>
    </Card>
  );
}

export function Badge({ text, children, className = "", variant, ...props }: {
  text?: string;
  children?: React.ReactNode;
  className?: string;
  variant?: string;
} & React.HTMLAttributes<HTMLSpanElement>) {
  const display = text ?? children ?? "";
  const lowered = (typeof text === "string" ? text : typeof children === "string" ? children : variant || "").toLowerCase();
  const style = lowered.includes("cancel") || lowered.includes("fail") || lowered.includes("reject") || lowered.includes("urgent") || lowered.includes("danger") || lowered.includes("red")
    ? "bg-red-100 text-red-700"
    : lowered.includes("pending") || lowered.includes("preparing") || lowered.includes("processing") || lowered.includes("priority") || lowered.includes("warn") || lowered.includes("amber")
      ? "bg-amber-100 text-amber-700"
      : lowered.includes("complete") || lowered.includes("deliver") || lowered.includes("done") || lowered.includes("confirm") || lowered.includes("active") || lowered.includes("success") || lowered.includes("routine") || lowered.includes("green")
        ? "bg-emerald-100 text-emerald-700"
        : "bg-indigo-100 text-indigo-700";
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${style} ${className}`} {...props}>{display}</span>;
}

export function EmptyState({ title, hint, description, action, className = "" }: {
  title: string;
  hint?: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  const sub = hint ?? description;
  return (
    <div className={`rounded-xl border border-dashed border-slate-300 px-6 py-10 text-center ${className}`}>
      <p className="font-semibold text-slate-700">{title}</p>
      {sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex items-center justify-center py-10">
      <div className="h-6 w-6 animate-spin rounded-full border-2 border-indigo-200 border-t-indigo-600" />
    </div>
  );
}

export function Modal({ title, children, onClose, isOpen = true }: { title: string; children: React.ReactNode; onClose: () => void; isOpen?: boolean }) {
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, isOpen]);
  if (!isOpen) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" onClick={onClose}>
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl animate-fade-up" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-bold text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Toast({ message }: { message: string }) {
  if (!message) return null;
  return (
    <div className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 rounded-xl bg-slate-950 px-5 py-3 text-sm font-medium text-white shadow-2xl animate-fade-up">
      {message}
    </div>
  );
}

export function ConfirmModal({ title, body, confirmLabel, onConfirm, onCancel }: {
  title: string;
  body: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" onClick={onCancel}>
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl animate-fade-up" onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-bold text-slate-900">{title}</h3>
        <p className="mt-2 text-sm text-slate-600">{body}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button onClick={onCancel} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
            Cancel
          </button>
          <button onClick={onConfirm} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700">
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function SearchInput({ value, onChange, placeholder, className = "", ...props }: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, "onChange" | "value">) {
  return (
    <div className={`relative ${className}`}>
      <span className="pointer-events-none absolute left-3 top-2.5 text-slate-400">⌕</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder ?? "Search…"}
        className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
        {...props}
      />
    </div>
  );
}
"""


def generate_layout_tsx(entities: list[dict], app_name: str) -> str:
    return f"""import {{ LayoutDashboard, LogOut, Menu, UserCircle, X }} from "lucide-react";
import {{ Link, NavLink, Outlet, useNavigate }} from "react-router-dom";
import {{ useState }} from "react";
import {{ useAuth }} from "../context/AuthContext";
import {{ ENTITIES }} from "../entities";

export default function Layout() {{
  const {{ user, logout }} = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const doLogout = () => {{
    logout();
    navigate("/login");
  }};

  const navClass = (isActive: boolean) =>
    `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${{isActive ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"}}`;

  const links = (
    <>
      <NavLink to="/" end className={{({{ isActive }}) => navClass(isActive)}} onClick={{() => setMenuOpen(false)}}>
        <LayoutDashboard className="h-4 w-4" /> Dashboard
      </NavLink>
      {{ENTITIES.map((e) => (
        <NavLink data-testid={{"af-entity-" + e.key}} key={{e.key}} to={{`/e/${{e.key}}`}} className={{({{ isActive }}) => navClass(isActive)}} onClick={{() => setMenuOpen(false)}}>
          <span className="h-1.5 w-1.5 rounded-full bg-current" /> {{e.label}}s
        </NavLink>
      ))}}
    </>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-64 shrink-0 flex-col bg-slate-950 text-slate-200 lg:flex">
        <div className="px-5 pb-5 pt-6">
          <span className="text-lg font-bold text-white">{app_name}</span>
          <p className="text-xs text-slate-400">Autonomous workspace</p>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {{links}}
        </nav>
        <div className="border-t border-slate-800 p-4">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
              {{(user?.name ?? "U").slice(0, 2).toUpperCase()}}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-white">{{user?.name}}</p>
              <p className="truncate text-xs text-slate-400">{{user?.email}}</p>
            </div>
            <button title="Logout" onClick={{doLogout}} className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {{menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={{() => setMenuOpen(false)}} />
          <aside className="absolute left-0 top-0 flex h-full w-64 flex-col bg-slate-950 text-slate-200">
            <div className="flex items-center justify-between px-5 pb-3 pt-6">
              <span className="text-lg font-bold text-white">{app_name}</span>
              <button onClick={{() => setMenuOpen(false)}} className="rounded-lg p-1 text-slate-400 hover:bg-slate-800" aria-label="Close menu">
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 px-3">{{links}}</nav>
          </aside>
        </div>
      )}}

      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
          <div className="flex items-center gap-3">
            <button onClick={{() => setMenuOpen(true)}} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label="Open menu">
              <Menu className="h-5 w-5" />
            </button>
            <p className="font-bold text-slate-900">{app_name}</p>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/profile" className="flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-indigo-600">
              <UserCircle className="h-5 w-5" /> {{user?.name?.split(" ")[0]}}
            </Link>
            <button onClick={{doLogout}} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 lg:hidden">
              Logout
            </button>
          </div>
        </header>
        <main className="mx-auto max-w-6xl p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}}
"""


def generate_dashboard_tsx(entities: list[dict], app_name: str, tagline: str) -> str:
    use_charts = _needs_charts(entities)
    chart_import = (
        'import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";\n'
        if use_charts else ""
    )
    chart_section = """
      <Card className="mt-5 p-5">
        <h2 className="mb-4 font-bold text-slate-900">Records Overview</h2>
        {loading ? (
          <Spinner />
        ) : (
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={ENTITIES.map((e) => ({ name: e.label, count: counts[e.plural] ?? 0 }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="name" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#6366f1" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </Card>""" if use_charts else ""
    return f"""import {{ useEffect, useState }} from "react";
import {{ api }} from "../api/client";
import {{ ENTITIES, Row }} from "../entities";
import {{ Card, EmptyState, Spinner, StatCard, Badge }} from "../components/ui";
{chart_import}

const TINTS = ["indigo", "emerald", "amber", "sky"];

export default function Dashboard() {{
  const [counts, setCounts] = useState<Record<string, number>>({{}});
  const [recent, setRecent] = useState<Record<string, Row[]>>({{}});
  const [loading, setLoading] = useState(true);

  useEffect(() => {{
    let alive = true;
    Promise.all(
      ENTITIES.map((e) =>
        api
          .list(e.plural)
          .then((rows: Row[]) => [e.plural, rows] as const)
          .catch(() => [e.plural, [] as Row[]] as const)
      )
    ).then((entries) => {{
      if (!alive) return;
      const c: Record<string, number> = {{}};
      const r: Record<string, Row[]> = {{}};
      for (const [plural, rows] of entries) {{
        c[plural] = rows.length;
        r[plural] = rows.slice(0, 4);
      }}
      setCounts(c);
      setRecent(r);
      setLoading(false);
    }});
    return () => {{
      alive = false;
    }};
  }}, []);

  const maxCount = Math.max(1, ...ENTITIES.map((x) => counts[x.plural] ?? 0));
  const barPct = (plural: string) => Math.round(((counts[plural] ?? 0) / maxCount) * 100);

  return (
    <div className="animate-fade-up">
      <div className="rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-700 to-slate-900 p-8 text-white shadow-lg">
        <h1 className="text-2xl font-extrabold">{app_name}</h1>
        <p className="mt-1 max-w-xl text-sm text-indigo-100">{tagline}</p>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {{ENTITIES.slice(0, 4).map((e, i) => (
          <StatCard key={{e.key}} label={{`${{e.label}}s`}} value={{loading ? "…" : counts[e.plural] ?? 0}} tint={{TINTS[i % TINTS.length]}} />
        ))}}
      </div>

      <Card className="mt-5 p-5">
        <h2 className="mb-4 font-bold text-slate-900">Records by Type</h2>
        {{loading ? (
          <Spinner />
        ) : (
          <div className="grid gap-2.5">
            {{ENTITIES.map((e) => (
              <div key={{e.key}} className="grid grid-cols-[130px_1fr_48px] items-center gap-3 text-sm">
                <span className="truncate font-medium text-slate-600">{{e.label}}s</span>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-sky-500 transition-all" style={{{{ width: barPct(e.plural) + "%" }}}} />
                </div>
                <span className="text-right font-bold text-slate-800">{{counts[e.plural] ?? 0}}</span>
              </div>
            ))}}
          </div>
        )}}
      </Card>
      {chart_section}
      {{ENTITIES.slice(0, 2).map((e) => (
        <Card key={{e.key}} className="mt-5 p-5">
          <h2 className="mb-3 font-bold text-slate-900">Recent {{e.label}}s</h2>
          {{loading ? (
            <Spinner />
          ) : (recent[e.plural] ?? []).length === 0 ? (
            <EmptyState title={{`No ${{e.label.toLowerCase()}}s yet`}} />
          ) : (
            <div className="divide-y divide-slate-100">
              {{(recent[e.plural] ?? []).map((row, idx) => (
                <div key={{row.id ?? idx}} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <span className="truncate font-medium text-slate-700">
                    {{row[e.fields[0]?.name ?? "id"] ?? `#${{row.id ?? idx + 1}}`}}
                  </span>
                  {{"status" in row ? <Badge text={{String(row.status)}} /> : <span className="text-xs text-slate-400">#{{row.id}}</span>}}
                </div>
              ))}}
            </div>
          )}}
        </Card>
      ))}}
    </div>
  );
}}
"""


def generate_entity_page_tsx() -> str:
    return """import { useCallback, useEffect, useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { EntityConfig, Row } from "../entities";
import { Badge, Button, Card, ConfirmModal, EmptyState, Modal, SearchInput, Spinner, Toast } from "../components/ui";

const PAGE_SIZE = 8;

export default function EntityPage({ entity }: { entity: EntityConfig }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Row | null>(null);
  const [form, setForm] = useState<Row>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<string>("id");
  const [sortDir, setSortDir] = useState<1 | -1>(1);
  const [page, setPage] = useState(1);
  const [confirmId, setConfirmId] = useState<number | null>(null);

  const flash = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(""), 2400);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRows(await api.list(entity.plural));
      setError("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load records");
    } finally {
      setLoading(false);
    }
  }, [entity.plural]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setQuery("");
    setPage(1);
    setSortKey("id");
    setSortDir(1);
  }, [entity.key]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const base = q
      ? rows.filter((r) => [r.id, ...entity.fields.map((f) => r[f.name])].some((v) => String(v ?? "").toLowerCase().includes(q)))
      : [...rows];
    base.sort((a, b) => {
      const av = sortKey === "id" ? a.id : a[sortKey];
      const bv = sortKey === "id" ? b.id : b[sortKey];
      if (av == null) return 1;
      if (bv == null) return -1;
      return (av > bv ? 1 : av < bv ? -1 : 0) * sortDir;
    });
    return base;
  }, [rows, query, sortKey, sortDir, entity]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  const pageRows = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const toggleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 1 ? -1 : 1));
    } else {
      setSortKey(key);
      setSortDir(1);
    }
    setPage(1);
  };

  const sortMark = (key: string) => (sortKey === key ? (sortDir === 1 ? " ▲" : " ▼") : "");

  const openCreate = () => {
    setEditing(null);
    setForm({});
    setFormError("");
    setModalOpen(true);
  };

  const openEdit = (row: Row) => {
    setEditing(row);
    setForm({ ...row });
    setFormError("");
    setModalOpen(true);
  };

  const save = async () => {
    if (saving) return;
    const missing = entity.fields
      .filter((f) => f.type !== "textarea")
      .filter((f) => String(form[f.name] ?? "").trim() === "")
      .map((f) => f.label);
    if (missing.length) {
      setFormError(`Please fill in: ${missing.join(", ")}`);
      return;
    }
    setFormError("");
    setSaving(true);
    try {
      if (editing?.id) {
        await api.update(entity.plural, editing.id, form);
        flash("Record updated");
      } else {
        await api.create(entity.plural, form);
        flash("Record created");
      }
      setModalOpen(false);
      await load();
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : "Save failed. Try again.");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    try {
      await api.remove(entity.plural, id);
      flash("Record deleted");
      setConfirmId(null);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Delete failed");
      setConfirmId(null);
    }
  };

  const setField = (name: string, value: string) => setForm((f) => ({ ...f, [name]: value }));

  return (
    <div className="animate-fade-up">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">{entity.label}s</h1>
          <p className="text-sm text-slate-500">Create, edit and manage {entity.label.toLowerCase()} records.</p>
        </div>
        <Button data-testid="af-create" onClick={openCreate}>
          <Plus className="h-4 w-4" /> Add {entity.label}
        </Button>
      </div>

      {error && (
        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
          <span className="flex-1">{error}</span>
          <button onClick={() => void load()} className="rounded-lg border border-red-200 px-3 py-1 text-xs font-semibold hover:bg-red-100">
            Retry
          </button>
        </div>
      )}

      <div className="mb-3 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-center">
        <SearchInput value={query} onChange={(v) => { setQuery(v); setPage(1); }} placeholder={`Search ${entity.label.toLowerCase()}s…`} />
        <p className="text-xs text-slate-500">{filtered.length} of {rows.length} records</p>
      </div>

      <Card>
        {loading ? (
          <Spinner />
        ) : rows.length === 0 ? (
          <EmptyState title={`No ${entity.label.toLowerCase()}s yet`} hint={`Add your first ${entity.label.toLowerCase()} to get started.`} />
        ) : filtered.length === 0 ? (
          <EmptyState title="No matches" hint={`Nothing matches "${query}".`} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3"><button onClick={() => toggleSort("id")} className="font-semibold uppercase hover:text-slate-600">ID{sortMark("id")}</button></th>
                  {entity.fields.map((f) => (
                    <th key={f.name} className="px-5 py-3"><button onClick={() => toggleSort(f.name)} className="font-semibold uppercase hover:text-slate-600">{f.label}{sortMark(f.name)}</button></th>
                  ))}
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody data-testid="af-rows">
                {pageRows.map((row, idx) => (
                  <tr key={row.id ?? idx} className="border-b border-slate-50 transition last:border-0 hover:bg-slate-50/70">
                    <td className="px-5 py-3 text-xs text-slate-400">#{row.id ?? idx + 1}</td>
                    {entity.fields.map((f) => (
                      <td key={f.name} className="px-5 py-3 text-slate-700">
                        {f.name === "status" ? <Badge text={String(row[f.name] ?? "active")} /> : String(row[f.name] ?? "—")}
                      </td>
                    ))}
                    <td className="px-5 py-3 text-right">
                      <button onClick={() => openEdit(row)} className="mr-1 rounded-lg p-2 text-slate-400 hover:bg-indigo-50 hover:text-indigo-600" title="Edit">
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button onClick={() => row.id !== undefined && setConfirmId(row.id)} className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-600" title="Delete">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {pageCount > 1 && (
        <div className="mt-3 flex items-center justify-between text-sm">
          <p className="text-slate-500">Page {safePage} of {pageCount}</p>
          <div className="flex gap-2">
            <Button variant="outline" className="btn-sm" disabled={safePage <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>Previous</Button>
            <Button variant="outline" className="btn-sm" disabled={safePage >= pageCount} onClick={() => setPage((p) => Math.min(pageCount, p + 1))}>Next</Button>
          </div>
        </div>
      )}

      {confirmId !== null && (
        <ConfirmModal
          title={`Delete ${entity.label}?`}
          body="This record will be permanently removed. This action cannot be undone."
          confirmLabel="Delete"
          onConfirm={() => void remove(confirmId)}
          onCancel={() => setConfirmId(null)}
        />
      )}

      {modalOpen && (
        <Modal title={editing ? `Edit ${entity.label}` : `New ${entity.label}`} onClose={() => setModalOpen(false)}>
          <div className="grid gap-3">
            {entity.fields.map((f) => (
              <label key={f.name} className="block text-sm font-semibold text-slate-600">
                {f.label}{f.type !== "textarea" && <span className="text-red-500"> *</span>}
                {f.type === "textarea" ? (
                  <textarea data-testid={"af-field-" + f.name} rows={3} value={form[f.name] ?? ""} onChange={(e) => setField(f.name, e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
                ) : (
                  <input data-testid={"af-field-" + f.name} type={f.type} value={form[f.name] ?? ""} onChange={(e) => setField(f.name, e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
                )}
              </label>
            ))}
            {formError && <p data-testid="af-form-error" role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{formError}</p>}
            <div className="mt-2 flex justify-end gap-2">
              <Button variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
              <Button data-testid="af-save" disabled={saving} onClick={() => void save()}>{saving ? "Saving…" : "Save"}</Button>
            </div>
          </div>
        </Modal>
      )}

      <Toast message={toast} />
    </div>
  );
}
"""


def generate_auth_pages_tsx(app_name: str) -> str:
    login = f"""import {{ FormEvent, useState }} from "react";
import {{ Link, useNavigate }} from "react-router-dom";
import {{ useAuth }} from "../context/AuthContext";
import {{ Button }} from "../components/ui";

export default function Login() {{
  const {{ login }} = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {{
    e.preventDefault();
    setBusy(true);
    setError("");
    try {{
      await login(email, password);
      navigate("/");
    }} catch (err) {{
      setError(err instanceof Error ? err.message : "Login failed");
    }} finally {{
      setBusy(false);
    }}
  }};

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 p-4">
      <form onSubmit={{submit}} className="w-full max-w-md rounded-2xl bg-white p-8 shadow-2xl animate-fade-up">
        <h1 className="text-2xl font-extrabold text-slate-900">{app_name}</h1>
        <p className="mt-1 text-sm text-slate-500">Sign in to continue.</p>
        <label className="mt-5 block text-sm font-semibold text-slate-600">
          Email
          <input type="email" required value={{email}} onChange={{(e) => setEmail(e.target.value)}} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="mt-3 block text-sm font-semibold text-slate-600">
          Password
          <input type="password" required value={{password}} onChange={{(e) => setPassword(e.target.value)}} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        {{error && <p className="mt-3 text-sm text-red-600">{{error}}</p>}}
        <Button disabled={{busy}} className="mt-5 w-full py-2.5">{{busy ? "Signing in…" : "Login"}}</Button>
        <p className="mt-4 text-center text-sm text-slate-500">
          No account? <Link to="/register" className="font-semibold text-indigo-600">Register</Link>
        </p>
      </form>
    </div>
  );
}}
"""
    register = f"""import {{ FormEvent, useState }} from "react";
import {{ Link, useNavigate }} from "react-router-dom";
import {{ useAuth }} from "../context/AuthContext";
import {{ Button }} from "../components/ui";

export default function Register() {{
  const {{ register }} = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {{
    e.preventDefault();
    setBusy(true);
    setError("");
    try {{
      await register(name, email, password);
      navigate("/");
    }} catch (err) {{
      setError(err instanceof Error ? err.message : "Registration failed");
    }} finally {{
      setBusy(false);
    }}
  }};

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 p-4">
      <form onSubmit={{submit}} className="w-full max-w-md rounded-2xl bg-white p-8 shadow-2xl animate-fade-up">
        <h1 className="text-2xl font-extrabold text-slate-900">Create account</h1>
        <p className="mt-1 text-sm text-slate-500">Join {app_name}.</p>
        <label className="mt-5 block text-sm font-semibold text-slate-600">
          Name
          <input required value={{name}} onChange={{(e) => setName(e.target.value)}} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="mt-3 block text-sm font-semibold text-slate-600">
          Email
          <input type="email" required value={{email}} onChange={{(e) => setEmail(e.target.value)}} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="mt-3 block text-sm font-semibold text-slate-600">
          Password (min 8 characters)
          <input type="password" required minLength={{8}} value={{password}} onChange={{(e) => setPassword(e.target.value)}} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        {{error && <p className="mt-3 text-sm text-red-600">{{error}}</p>}}
        <Button disabled={{busy}} className="mt-5 w-full py-2.5">{{busy ? "Creating…" : "Create Account"}}</Button>
        <p className="mt-4 text-center text-sm text-slate-500">
          Have an account? <Link to="/login" className="font-semibold text-indigo-600">Login</Link>
        </p>
      </form>
    </div>
  );
}}
"""
    return login + "\n// ---- split marker ----\n" + register


def generate_profile_tsx() -> str:
    return """import { useAuth } from "../context/AuthContext";
import { Card } from "../components/ui";

export default function Profile() {
  const { user } = useAuth();
  return (
    <div className="animate-fade-up">
      <h1 className="mb-4 text-xl font-bold text-slate-900">Profile</h1>
      <Card className="max-w-md p-6">
        <div className="grid gap-2 text-sm">
          <div className="flex justify-between border-b border-slate-100 py-2"><span className="text-slate-500">Name</span><span className="font-medium">{user?.name}</span></div>
          <div className="flex justify-between border-b border-slate-100 py-2"><span className="text-slate-500">Email</span><span className="font-medium">{user?.email}</span></div>
          <div className="flex justify-between py-2"><span className="text-slate-500">User ID</span><span className="font-medium">#{user?.id}</span></div>
        </div>
      </Card>
    </div>
  );
}
"""


def generate_app_tsx(entities: list[dict]) -> str:
    return """import { Navigate, Route, Routes, useParams } from "react-router-dom";
import Layout from "./components/Layout";
import { useAuth } from "./context/AuthContext";
import { entityByKey } from "./entities";
import EntityPage from "./pages/EntityPage";
import Dashboard from "./pages/Dashboard";
import Profile from "./pages/Profile";
import NotFound from "./pages/NotFound";
import Login from "./pages/Login";
import Register from "./pages/Register";
import { Spinner } from "./components/ui";

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        path="/"
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="e/:key" element={<EntityGate />} />
        <Route path="profile" element={<Profile />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function EntityGate() {
  const { key } = useParams<{ key: string }>();
  const entity = entityByKey(key);
  if (!entity) return <NotFound />;
  return <EntityPage key={entity.key} entity={entity} />;
}
"""


def generate_not_found_tsx() -> str:
    return """import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 p-4">
      <p className="text-6xl font-extrabold text-indigo-600">404</p>
      <p className="mt-2 font-semibold text-slate-700">Page not found</p>
      <Link to="/" className="mt-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">
        Back to Dashboard
      </Link>
    </div>
  );
}
"""


def generate_frontend_files(
    entities: list[dict], app_name: str, tagline: str = "", theme: dict | None = None, *, ui=None
) -> dict[str, str]:
    """Generate the complete React 18 + Vite + TypeScript + Tailwind application."""
    entities = normalize_entities(entities)
    configs = _entity_configs(entities)
    auth_pages = generate_auth_pages_tsx(app_name)
    login_src, register_src = auth_pages.split("\n// ---- split marker ----\n")
    return {
        "frontend/package.json": generate_package_json(entities, app_name),
        "frontend/vite.config.ts": generate_vite_config(),
        "frontend/tsconfig.json": generate_tsconfig(),
        "frontend/tailwind.config.js": generate_tailwind_config(),
        "frontend/postcss.config.js": generate_postcss_config(),
        "frontend/index.html": generate_index_html(app_name),
        "frontend/src/main.tsx": generate_main_tsx(ui),
        "frontend/src/index.css": generate_index_css(theme),
        "frontend/src/config.ts": generate_config_ts(),
        "frontend/src/entities.ts": generate_types_ts(entities),
        "frontend/src/api/client.ts": generate_api_client_ts(),
        "frontend/src/context/AuthContext.tsx": generate_auth_context_tsx(),
        "frontend/src/components/ui.tsx": generate_ui_tsx(),
        "frontend/src/components/Layout.tsx": generate_layout_tsx(configs, app_name),
        "frontend/src/pages/Dashboard.tsx": generate_dashboard_tsx(configs, app_name, tagline),
        "frontend/src/pages/EntityPage.tsx": generate_entity_page_tsx(),
        "frontend/src/pages/Login.tsx": login_src,
        "frontend/src/pages/Register.tsx": register_src,
        "frontend/src/pages/Profile.tsx": generate_profile_tsx(),
        "frontend/src/pages/NotFound.tsx": generate_not_found_tsx(),
        "frontend/src/App.tsx": generate_app_tsx(configs),
    }

def record_smoke_journey(entities):
    """Exercise a real write and fresh-session read for a generated CRUD view."""
    from secrets import token_hex

    for view in _entity_configs(normalize_entities(entities)):
        fields = view["fields"]
        marker = next((f for f in fields if f["type"] in ("text", "textarea")
                       and f["name"] not in ("status", "role")), None)
        if not marker:
            continue
        value = "check-" + token_hex(5)
        visit = dict(action="click", target="af-entity-" + view["key"])
        outcome = dict(action="expect", target="af-rows", value=value)
        steps = [visit, dict(action="click", target="af-create")]
        for field in fields:
            sample = {"number": "7", "date": "2026-01-04"}.get(field["type"], "true")
            steps.append(dict(action="fill", target="af-field-" + field["name"],
                              value=value if field == marker else sample))
        steps.extend([dict(action="click", target="af-save"), outcome])
        return dict(name="Create and reopen " + view["label"], steps=steps,
                    persists_record=True, after_reload=[visit, outcome])
    return None
