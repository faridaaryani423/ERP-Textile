import React, { useEffect, useState, useCallback } from "react";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { toast } from "sonner";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import { Checkbox } from "../components/ui/checkbox";
import {
  AlertDialog, AlertDialogTrigger, AlertDialogContent,
  AlertDialogHeader, AlertDialogTitle, AlertDialogDescription,
  AlertDialogFooter, AlertDialogCancel, AlertDialogAction,
} from "../components/ui/alert-dialog";
import {
  Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "../components/ui/dialog";
import { Users, UserPlus, Pencil, Trash2, Loader2, ShieldCheck, KeyRound } from "lucide-react";

const ROLE_OPTIONS = [
  { value: "owner",      en: "Owner",      id: "Pemilik" },
  { value: "production", en: "Production", id: "Produksi" },
  { value: "warehouse",  en: "Warehouse",  id: "Gudang" },
  { value: "purchasing", en: "Purchasing", id: "Pembelian" },
  { value: "sales",      en: "Sales",      id: "Penjualan" },
  { value: "accounting", en: "Accounting", id: "Akuntansi" },
];

const roleLabel = (r) => ROLE_OPTIONS.find((x) => x.value === r)?.en || r;
const roleLabelId = (r) => ROLE_OPTIONS.find((x) => x.value === r)?.id || r;

export default function UserAdmin() {
  const { user: me, refreshMe } = useAuth();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const list = await api.listUsers();
      setUsers(list);
    } catch (_e) {
      toast.error("Failed to load users");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const [editOpen, setEditOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ email: "", name: "", roles: ["production"], password: "" });
  const [submitting, setSubmitting] = useState(false);

  const openCreate = () => {
    setEditing(null);
    setForm({ email: "", name: "", roles: ["production"], password: "" });
    setEditOpen(true);
  };
  const openEdit = (u) => {
    setEditing(u);
    setForm({ email: u.email, name: u.name, roles: [...(u.roles || [])], password: "" });
    setEditOpen(true);
  };

  const toggleRole = (r) => {
    setForm((f) => {
      const has = f.roles.includes(r);
      const next = has ? f.roles.filter((x) => x !== r) : [...f.roles, r];
      return { ...f, roles: next };
    });
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    if (form.roles.length === 0) { toast.error("Assign at least one role"); return; }
    if (!editing) {
      if (!form.email || !form.name || !form.password) { toast.error("Email, name and password are required"); return; }
      if (form.password.length < 6) { toast.error("Password must be at least 6 characters"); return; }
      setSubmitting(true);
      try {
        await api.createUser(form);
        toast.success(`User created: ${form.email}`);
        setEditOpen(false);
        await load();
      } catch (err) {
        toast.error(err?.response?.data?.detail || "Failed to create user");
      } finally { setSubmitting(false); }
    } else {
      const patch = {};
      if (form.name && form.name !== editing.name) patch.name = form.name;
      const prevRoles = [...(editing.roles || [])].sort().join(",");
      const newRoles = [...form.roles].sort().join(",");
      if (newRoles !== prevRoles) patch.roles = form.roles;
      if (form.password) {
        if (form.password.length < 6) { toast.error("Password must be at least 6 characters"); return; }
        patch.password = form.password;
      }
      if (Object.keys(patch).length === 0) { setEditOpen(false); return; }
      setSubmitting(true);
      try {
        await api.updateUser(editing.id, patch);
        toast.success(`User updated: ${editing.email}`);
        setEditOpen(false);
        await load();
        if (editing.id === me.id) await refreshMe();
      } catch (err) {
        toast.error(err?.response?.data?.detail || "Failed to update user");
      } finally { setSubmitting(false); }
    }
  };

  const [deletingId, setDeletingId] = useState(null);
  const onDelete = async (u) => {
    setDeletingId(u.id);
    try {
      const res = await api.deleteUser(u.id);
      toast.success(`User deleted: ${u.email}`);
      if (res.self_deleted) {
        toast.info("You deleted your own account — logging out.");
        setTimeout(() => {
          localStorage.removeItem("erp_token");
          window.location.href = "/login";
        }, 800);
        return;
      }
      await load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Failed to delete user");
    } finally { setDeletingId(null); }
  };

  // Owner-delete rules: a user that HAS the owner role can only be deleted by themselves
  const isOwnerUser = (u) => (u.roles || []).includes("owner");
  const canDelete = (u) => (isOwnerUser(u) ? u.id === me?.id : true);

  return (
    <div data-testid="user-admin-page">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
            USER ADMINISTRATION
          </h1>
          <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
            Administrasi Pengguna · Multi-Role Assignment
          </div>
        </div>
        <Dialog open={editOpen} onOpenChange={setEditOpen}>
          <DialogTrigger asChild>
            <Button
              onClick={openCreate}
              className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground h-11 px-6 font-semibold"
              data-testid="btn-add-user"
            >
              <UserPlus className="w-4 h-4 mr-2" />
              Add User
              <span className="ml-2 text-[10px] tracking-[0.2em] uppercase opacity-70">Tambah</span>
            </Button>
          </DialogTrigger>
          <DialogContent className="rounded-none border-border max-w-md" data-testid="user-dialog">
            <DialogHeader>
              <DialogTitle className="font-display text-2xl tracking-tighter">
                {editing ? "Edit User" : "Add New User"}
              </DialogTitle>
              <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
                {editing ? "Ubah Pengguna" : "Tambah Pengguna · Multi-role assignment"}
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={onSubmit} className="space-y-4 mt-2" data-testid="user-form">
              <Field label="Email" sub="Surel">
                <Input
                  type="email" required disabled={!!editing}
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="rounded-none border-border h-10"
                  data-testid="user-email"
                />
              </Field>
              <Field label="Full Name" sub="Nama Lengkap">
                <Input
                  required value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="rounded-none border-border h-10"
                  data-testid="user-name"
                />
              </Field>

              <div className="flex flex-col gap-2">
                <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                  <span>Roles · Assign one or more</span>
                  <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">
                    Peran · {form.roles.length} selected
                  </span>
                </Label>
                <div className="border border-border divide-y divide-border" data-testid="user-roles-list">
                  {ROLE_OPTIONS.map((r) => {
                    const checked = form.roles.includes(r.value);
                    return (
                      <label
                        key={r.value}
                        htmlFor={`role-${r.value}`}
                        className={`flex items-center gap-3 px-3 py-2.5 cursor-pointer transition-colors ${
                          checked ? "bg-accent" : "hover:bg-accent/40"
                        }`}
                      >
                        <Checkbox
                          id={`role-${r.value}`}
                          checked={checked}
                          onCheckedChange={() => toggleRole(r.value)}
                          className="rounded-none"
                          data-testid={`role-checkbox-${r.value}`}
                        />
                        <div className="flex flex-col leading-tight">
                          <span className="text-sm font-semibold">{r.en}</span>
                          <span className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">
                            {r.id}
                          </span>
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>

              <Field
                label={editing ? "New Password (optional)" : "Password"}
                sub={editing ? "Kata Sandi Baru (opsional)" : "Kata Sandi · min 6 chars"}
              >
                <div className="relative">
                  <KeyRound className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    type="password"
                    placeholder={editing ? "Leave blank to keep current" : "••••••••"}
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                    className="rounded-none border-border h-10 pl-9 font-mono"
                    data-testid="user-password"
                  />
                </div>
              </Field>
              {editing && editing.id === me?.id && (editing.roles || []).includes("owner") && !form.roles.includes("owner") && (
                <div className="text-xs border border-[hsl(var(--warning))] bg-[hsl(var(--warning))]/10 p-2 font-mono">
                  ⚠ You are removing the owner role from your own account. You will lose access to user administration.
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" className="rounded-none" onClick={() => setEditOpen(false)} data-testid="user-cancel">
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={submitting || form.roles.length === 0}
                  className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
                  data-testid="user-save"
                >
                  {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                  {editing ? "Save Changes" : "Create User"}
                </Button>
              </div>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Card className="rounded-none border-border" data-testid="users-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <Users className="w-4 h-4 text-secondary" />
            <div>
              <div className="font-display font-bold tracking-tight">All Users</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                Daftar Pengguna · {users.length} total · {users.filter((u) => (u.roles || []).includes("owner")).length} owner(s)
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.2em] uppercase text-muted-foreground">
            <ShieldCheck className="w-3.5 h-3.5 text-[hsl(var(--success))]" />
            Owner-only access
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="users-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Name</Th><Th>Email</Th><Th>Roles</Th><Th>Created</Th><Th className="text-right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">Loading users…</td></tr>
              )}
              {!loading && users.length === 0 && (
                <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">No users yet.</td></tr>
              )}
              {users.map((u) => {
                const isMe = u.id === me?.id;
                const deletable = canDelete(u);
                const userIsOwner = (u.roles || []).includes("owner");
                return (
                  <tr key={u.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`user-row-${u.email}`}>
                    <Td>
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 bg-accent border border-border flex items-center justify-center font-mono text-[11px] font-bold">
                          {u.name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
                        </div>
                        <div className="flex flex-col leading-tight">
                          <span className="font-semibold">{u.name}</span>
                          {isMe && (
                            <span className="text-[9px] tracking-[0.22em] uppercase text-primary font-mono">You</span>
                          )}
                        </div>
                      </div>
                    </Td>
                    <Td mono className="text-xs">{u.email}</Td>
                    <Td>
                      <div className="flex flex-wrap gap-1">
                        {(u.roles || []).map((r) => (
                          <span
                            key={r}
                            className={`inline-flex items-center px-2 py-0.5 border font-mono text-[10px] tracking-[0.18em] uppercase ${
                              r === "owner" ? "border-primary text-primary" : "border-secondary text-secondary"
                            }`}
                          >
                            {roleLabel(r)}
                          </span>
                        ))}
                      </div>
                    </Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {new Date(u.created_at).toLocaleDateString("en-GB")}
                    </Td>
                    <Td className="text-right">
                      <div className="flex items-center justify-end gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => openEdit(u)}
                          className="rounded-none h-8 border-border"
                          data-testid={`btn-edit-${u.email}`}
                        >
                          <Pencil className="w-3.5 h-3.5 mr-1.5" /> Edit
                        </Button>
                        {deletable ? (
                          <AlertDialog>
                            <AlertDialogTrigger asChild>
                              <Button
                                variant="outline"
                                size="sm"
                                disabled={deletingId === u.id}
                                className="rounded-none h-8 border-primary text-primary hover:bg-primary hover:text-primary-foreground"
                                data-testid={`btn-delete-${u.email}`}
                              >
                                {deletingId === u.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5 mr-1.5" />}
                                {isMe && userIsOwner ? "Delete Self" : "Delete"}
                              </Button>
                            </AlertDialogTrigger>
                            <AlertDialogContent className="rounded-none border-border" data-testid="confirm-delete-dialog">
                              <AlertDialogHeader>
                                <AlertDialogTitle className="font-display tracking-tighter text-2xl">
                                  Delete this user?
                                </AlertDialogTitle>
                                <AlertDialogDescription>
                                  <span className="font-mono text-[10px] tracking-[0.22em] uppercase">Hapus pengguna ini?</span>
                                  <br /><br />
                                  This permanently removes <span className="font-mono font-semibold">{u.email}</span>{" "}
                                  ({(u.roles || []).map(roleLabel).join(", ")}).
                                  {isMe && userIsOwner && (
                                    <span className="block mt-3 border-l-2 border-primary pl-3 text-primary">
                                      You are deleting your own owner account. You will be logged out immediately.
                                    </span>
                                  )}
                                </AlertDialogDescription>
                              </AlertDialogHeader>
                              <AlertDialogFooter>
                                <AlertDialogCancel className="rounded-none">Cancel</AlertDialogCancel>
                                <AlertDialogAction
                                  className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
                                  onClick={() => onDelete(u)}
                                  data-testid={`confirm-delete-${u.email}`}
                                >
                                  Yes, delete
                                </AlertDialogAction>
                              </AlertDialogFooter>
                            </AlertDialogContent>
                          </AlertDialog>
                        ) : (
                          <Button
                            variant="outline" size="sm" disabled
                            className="rounded-none h-8 border-border text-muted-foreground cursor-not-allowed"
                            title="Owner accounts can only be deleted by themselves"
                            data-testid={`btn-delete-disabled-${u.email}`}
                          >
                            <Trash2 className="w-3.5 h-3.5 mr-1.5" /> Locked
                          </Button>
                        )}
                      </div>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="px-6 py-3 border-t border-border bg-accent/20 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
          Rule · A user with the Owner role can be deleted only by themselves. Last remaining owner is protected.
        </div>
      </Card>
    </div>
  );
}

function Field({ label, sub, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
        <span>{label}</span>
        <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">{sub}</span>
      </Label>
      {children}
    </div>
  );
}
function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
