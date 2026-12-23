/**
 * Auth state management using Zustand.
 *
 * Keeps the current user in memory and the JWT in localStorage. On mount,
 * the AuthProvider attempts to fetch the user's profile using any stored
 * token; if that fails the user is treated as logged out.
 */
"use client";

import { create } from "zustand";
import {
  api,
  ApiError,
  clearStoredToken,
  getStoredToken,
  setStoredToken,
  type User,
} from "./api";

interface AuthState {
  user: User | null;
  token: string | null;
  status: "loading" | "authenticated" | "unauthenticated";
  error: string | null;

  login: (username: string, password: string) => Promise<void>;
  register: (payload: {
    username: string;
    email: string;
    password: string;
    full_name?: string;
  }) => Promise<void>;
  logout: () => void;
  bootstrap: () => Promise<void>;
  clearError: () => void;
}

export const useAuth = create<AuthState>((set, get) => ({
  user: null,
  token: getStoredToken(),
  status: "loading",
  error: null,

  async login(username, password) {
    try {
      set({ error: null });
      const { access_token } = await api.login({ username, password });
      setStoredToken(access_token);
      set({ token: access_token, status: "loading" });
      const user = await api.getMe();
      set({ user, status: "authenticated" });
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : "Login failed unexpectedly.";
      set({ error: msg, status: "unauthenticated", user: null, token: null });
      clearStoredToken();
      throw err;
    }
  },

  async register(payload) {
    try {
      set({ error: null });
      const { access_token } = await api.register(payload);
      setStoredToken(access_token);
      set({ token: access_token, status: "loading" });
      const user = await api.getMe();
      set({ user, status: "authenticated" });
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : "Registration failed.";
      set({ error: msg, status: "unauthenticated", user: null, token: null });
      clearStoredToken();
      throw err;
    }
  },

  logout() {
    clearStoredToken();
    set({ user: null, token: null, status: "unauthenticated", error: null });
  },

  async bootstrap() {
    const token = getStoredToken();
    if (!token) {
      set({ status: "unauthenticated" });
      return;
    }
    try {
      const user = await api.getMe();
      set({ user, status: "authenticated" });
    } catch {
      clearStoredToken();
      set({ status: "unauthenticated", user: null, token: null });
    }
  },

  clearError() {
    set({ error: null });
  },
}));
