import React from "react";
import { useApp, ROLE_LABEL } from "../../context/AppContext";
import { useAuth } from "../../context/AuthContext";
import {
  DropdownMenu, DropdownMenuTrigger, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator,
} from "../ui/dropdown-menu";
import { Button } from "../ui/button";
import { Sun, Moon, Menu, ChevronDown, LogOut, ShieldCheck, Repeat, Check } from "lucide-react";

function initials(name = "") {
  return name.split(" ").map((p) => p[0]).filter(Boolean).slice(0, 2).join("").toUpperCase() || "U";
}

export function Header({ onMenuClick }) {
  const { theme, setTheme, activeRole, setActiveRole, userRoles } = useApp();
  const { user, logout } = useAuth();
  const lbl = ROLE_LABEL[activeRole] || ROLE_LABEL.owner;
  const multiRole = (userRoles?.length || 0) > 1;

  return (
    <header
      className="sticky top-0 z-30 bg-card/95 backdrop-blur border-b border-border"
      data-testid="app-header"
    >
      <div className="flex items-center justify-between px-4 md:px-6 h-16 gap-2">
        <div className="flex items-center gap-3 min-w-0">
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden rounded-none"
            onClick={onMenuClick}
            data-testid="menu-toggle"
          >
            <Menu className="w-5 h-5" />
          </Button>
          <div className="hidden md:flex flex-col leading-tight">
            <span className="font-mono text-[10px] tracking-[0.3em] uppercase text-muted-foreground">
              Active Module
            </span>
            <span className="font-display font-bold tracking-tight">
              {lbl.en} <span className="text-muted-foreground font-normal text-sm">/ {lbl.id_label}</span>
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 md:gap-3">
          <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 border border-border bg-background">
            <span className="live-dot inline-block w-2 h-2 bg-[hsl(var(--success))] rounded-full" />
            <span className="font-mono text-[10px] tracking-[0.2em] uppercase">
              Live · Tersambung
            </span>
          </div>

          {/* Theme toggle */}
          <Button
            variant="outline"
            size="icon"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            className="rounded-none border-border"
            data-testid="theme-toggle"
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </Button>

          {/* Role switcher — only when the user has more than one role */}
          {multiRole && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  className="rounded-none border-border h-10 gap-2 px-2 md:px-3"
                  data-testid="role-switcher"
                >
                  <Repeat className="w-3.5 h-3.5" />
                  <div className="hidden md:flex flex-col items-start leading-tight">
                    <span className="font-mono text-[9px] tracking-[0.22em] uppercase text-muted-foreground">Role</span>
                    <span className="text-xs font-semibold">{lbl.en}</span>
                  </div>
                  <span className="md:hidden text-xs font-semibold uppercase">{activeRole.slice(0, 3)}</span>
                  <ChevronDown className="w-3.5 h-3.5 opacity-60" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="end"
                className="rounded-none border-border w-64"
                data-testid="role-menu"
              >
                <DropdownMenuLabel className="font-mono text-[10px] tracking-[0.25em] uppercase text-muted-foreground">
                  Switch Role · Ganti Peran
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                {userRoles.map((r) => {
                  const rl = ROLE_LABEL[r] || { en: r, id_label: r };
                  const active = r === activeRole;
                  return (
                    <DropdownMenuItem
                      key={r}
                      onClick={() => setActiveRole(r)}
                      data-testid={`role-option-${r}`}
                      className="rounded-none cursor-pointer flex items-center gap-3 py-2.5"
                    >
                      <Check className={`w-3.5 h-3.5 ${active ? "text-primary" : "opacity-0"}`} />
                      <div className="flex flex-col leading-tight">
                        <span className="text-sm font-semibold">{rl.en}</span>
                        <span className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">
                          {rl.id_label}
                        </span>
                      </div>
                    </DropdownMenuItem>
                  );
                })}
              </DropdownMenuContent>
            </DropdownMenu>
          )}

          {/* User menu */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="outline"
                className="rounded-none border-border h-10 gap-2 px-2 md:px-3"
                data-testid="user-menu-trigger"
              >
                <div className="w-7 h-7 bg-primary text-primary-foreground flex items-center justify-center font-mono text-[11px] font-bold">
                  {initials(user?.name)}
                </div>
                <div className="hidden md:flex flex-col items-start leading-tight">
                  <span className="text-xs font-semibold truncate max-w-[140px]">{user?.name || "User"}</span>
                  <span className="text-[10px] text-muted-foreground">{lbl.en}</span>
                </div>
                <ChevronDown className="w-4 h-4 opacity-60" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="end"
              className="rounded-none border-border w-72"
              data-testid="user-menu"
            >
              <DropdownMenuLabel className="font-mono text-[10px] tracking-[0.25em] uppercase text-muted-foreground">
                Signed In · Masuk Sebagai
              </DropdownMenuLabel>
              <div className="px-2 pb-2 pt-1">
                <div className="text-sm font-semibold">{user?.name}</div>
                <div className="font-mono text-[10px] text-muted-foreground truncate">{user?.email}</div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {(userRoles || []).map((r) => {
                    const rl = ROLE_LABEL[r] || { en: r };
                    const active = r === activeRole;
                    return (
                      <span
                        key={r}
                        className={`inline-flex items-center gap-1 px-2 py-0.5 border font-mono text-[10px] tracking-[0.18em] uppercase ${
                          active ? "border-primary text-primary" : "border-border text-muted-foreground"
                        }`}
                        data-testid={`user-role-pill-${r}`}
                      >
                        {active && <ShieldCheck className="w-3 h-3" />} {rl.en}
                      </span>
                    );
                  })}
                </div>
              </div>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onClick={logout}
                data-testid="btn-logout"
                className="rounded-none cursor-pointer text-primary focus:text-primary py-2.5"
              >
                <LogOut className="w-4 h-4 mr-2" />
                <div className="flex flex-col leading-tight">
                  <span className="text-sm font-semibold">Sign Out</span>
                  <span className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">Keluar</span>
                </div>
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
}

export default Header;
