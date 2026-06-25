import React, { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { Navigate } from "react-router-dom";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import { Loader2, Eye, EyeOff, LogIn } from "lucide-react";

const QUICK_LOGINS = [
  { label: "Owner",      email: "owner@twintextil.co.id",      password: "Owner@2026" },
  { label: "Production", email: "production@twintextil.co.id", password: "Demo@2026" },
  { label: "Warehouse",  email: "warehouse@twintextil.co.id",  password: "Demo@2026" },
  { label: "Purchasing", email: "purchasing@twintextil.co.id", password: "Demo@2026" },
  { label: "Sales",      email: "sales@twintextil.co.id",      password: "Demo@2026" },
  { label: "Accounting", email: "accounting@twintextil.co.id", password: "Demo@2026" },
  { label: "Supervisor", email: "supervisor@twintextil.co.id", password: "Demo@2026" },
];

export default function Login() {
  const { isAuthenticated, login, checking } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background" data-testid="login-checking">
        <div className="font-display text-xl tracking-tighter">LOADING…</div>
      </div>
    );
  }
  if (isAuthenticated) return <Navigate to="/" replace />;

  const onSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const res = await login(email.trim().toLowerCase(), password);
    setBusy(false);
    if (!res.ok) setError(res.error || "Login failed");
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-background" data-testid="login-page">
      {/* Brand panel */}
      <div className="hidden lg:flex flex-col justify-between p-12 bg-card border-r border-border relative overflow-hidden">
        <div>
          <div className="flex items-center gap-3 mb-12">
            <div className="w-10 h-10 bg-primary text-primary-foreground flex items-center justify-center font-display font-black text-lg">
              T
            </div>
            <div>
              <div className="font-display font-black text-xl tracking-tighter leading-none">TWIN TEXTIL</div>
              <div className="text-[9px] tracking-[0.3em] uppercase text-muted-foreground mt-1">
                ERP · v1.0
              </div>
            </div>
          </div>

          <h1 className="font-display text-5xl font-black tracking-tighter leading-[0.95] max-w-md">
            Run your textile floor in real time.
          </h1>
          <p className="font-mono text-[11px] tracking-[0.25em] uppercase text-muted-foreground mt-6">
            Jalankan Pabrik Kain · Waktu Nyata
          </p>

          <ul className="mt-12 space-y-4 max-w-md">
            {[
              ["Live factory feed", "Umpan pabrik langsung"],
              ["Production → Warehouse sync", "Sinkron Produksi ke Gudang"],
              ["Role-based access control", "Kontrol Akses Berbasis Peran"],
            ].map(([en, id]) => (
              <li key={en} className="flex items-start gap-3 border-l-2 border-primary pl-4">
                <div>
                  <div className="font-semibold text-sm">{en}</div>
                  <div className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">{id}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <div className="font-mono text-[10px] tracking-[0.25em] uppercase text-muted-foreground">
          CV TWIN TEXTIL · BUILD 2026.02
        </div>
      </div>

      {/* Form panel */}
      <div className="flex items-center justify-center p-6 md:p-12">
        <Card className="w-full max-w-md rounded-none border-border p-8">
          <div className="mb-8">
            <div className="text-[10px] tracking-[0.3em] uppercase text-muted-foreground font-mono">
              Sign In · Masuk
            </div>
            <h2 className="font-display text-3xl font-black tracking-tighter mt-1">
              Welcome back
            </h2>
            <p className="text-sm text-muted-foreground mt-2">
              Authenticate to access your role&apos;s workspace.
            </p>
          </div>

          <form onSubmit={onSubmit} className="space-y-5" data-testid="login-form">
            <div className="flex flex-col gap-1.5">
              <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                <span>Email</span>
                <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Surel</span>
              </Label>
              <Input
                type="email"
                autoComplete="email"
                required
                placeholder="owner@twintextil.co.id"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="rounded-none border-border h-11"
                data-testid="login-email"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                <span>Password</span>
                <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Kata Sandi</span>
              </Label>
              <div className="relative">
                <Input
                  type={showPw ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="rounded-none border-border h-11 pr-10 font-mono"
                  data-testid="login-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-muted-foreground hover:text-foreground"
                  data-testid="toggle-password-visibility"
                  aria-label="Toggle password"
                >
                  {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="border border-primary bg-primary/10 px-3 py-2 text-sm text-primary font-mono" data-testid="login-error">
                {error}
              </div>
            )}

            <Button
              type="submit"
              disabled={busy}
              className="rounded-none w-full h-11 bg-primary hover:bg-primary/90 text-primary-foreground font-semibold"
              data-testid="login-submit"
            >
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <LogIn className="w-4 h-4 mr-2" />}
              Sign In
              <span className="ml-2 text-[10px] tracking-[0.2em] uppercase opacity-70">Masuk</span>
            </Button>
          </form>

          <div className="mt-8">
            <div className="text-[9px] tracking-[0.3em] uppercase text-muted-foreground font-mono mb-3">
              Quick demo logins · Login Cepat
            </div>
            <div className="grid grid-cols-2 gap-2">
              {QUICK_LOGINS.map((q) => (
                <button
                  key={q.email}
                  type="button"
                  onClick={() => { setEmail(q.email); setPassword(q.password); }}
                  className="border border-border px-3 py-2 text-left text-xs hover:border-foreground/60 transition-colors"
                  data-testid={`quick-login-${q.label.toLowerCase()}`}
                >
                  <div className="font-semibold">{q.label}</div>
                  <div className="font-mono text-[10px] text-muted-foreground truncate">{q.email}</div>
                </button>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
