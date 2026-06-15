import React from "react";
import { useApp, ROLES } from "../../context/AppContext";
import {
  DropdownMenu, DropdownMenuTrigger, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator,
} from "../ui/dropdown-menu";
import { Button } from "../ui/button";
import { Sun, Moon, Menu, ChevronDown, UserCircle2, CircleDot } from "lucide-react";

const ROLE_AVATAR = {
  owner:      { initials: "OW", name: "Andini Pratama",  title: "Chief Owner" },
  production: { initials: "PR", name: "Budi Santoso",    title: "Production Lead" },
  warehouse:  { initials: "WH", name: "Siti Rahma",      title: "Warehouse Mgr." },
  sales:      { initials: "SL", name: "Rizky Wijaya",    title: "Sales Officer" },
  accounting: { initials: "AC", name: "Putri Indah",     title: "Accountant" },
};

export function Header({ onMenuClick }) {
  const { role, setRole, theme, setTheme } = useApp();
  const current = ROLES.find((r) => r.id === role) || ROLES[0];
  const persona = ROLE_AVATAR[role];

  return (
    <header
      className="sticky top-0 z-30 bg-card/95 backdrop-blur border-b border-border"
      data-testid="app-header"
    >
      <div className="flex items-center justify-between px-4 md:px-6 h-16">
        <div className="flex items-center gap-3">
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
              {current.en} <span className="text-muted-foreground font-normal text-sm">/ {current.id_label}</span>
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 md:gap-3">
          <div className="hidden md:flex items-center gap-2 px-3 py-1.5 border border-border bg-background">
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

          {/* Role switcher */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="outline"
                className="rounded-none border-border h-10 gap-2 px-3 md:px-4"
                data-testid="role-switcher"
              >
                <div className="w-7 h-7 bg-primary text-primary-foreground flex items-center justify-center font-mono text-[11px] font-bold">
                  {persona.initials}
                </div>
                <div className="hidden md:flex flex-col items-start leading-tight">
                  <span className="text-xs font-semibold">{persona.name}</span>
                  <span className="text-[10px] text-muted-foreground">{persona.title}</span>
                </div>
                <ChevronDown className="w-4 h-4 opacity-60" />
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
              {ROLES.map((r) => (
                <DropdownMenuItem
                  key={r.id}
                  data-testid={`role-option-${r.id}`}
                  onClick={() => setRole(r.id)}
                  className="rounded-none cursor-pointer flex items-center gap-3 py-2.5"
                >
                  <CircleDot
                    className={`w-3.5 h-3.5 ${role === r.id ? "text-primary" : "text-muted-foreground/40"}`}
                  />
                  <div className="flex flex-col leading-tight">
                    <span className="text-sm font-semibold">{r.en}</span>
                    <span className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">
                      {r.id_label}
                    </span>
                  </div>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
}

export default Header;
