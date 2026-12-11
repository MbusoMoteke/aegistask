import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { Platform } from "react-native";

import { createApi, type Api } from "./api";

const STORAGE_KEY = "aegis:settings:v1";
const BACKEND_PORT = 8000;

export interface Settings {
  serverUrl: string;
  userId: string;
}

/**
 * Best guess at the backend address.
 * In Expo Go, hostUri is the computer running `npx expo start` (e.g. "192.168.1.20:8081"),
 * which in dev is the same computer running uvicorn, so swap in port 8000.
 */
export function defaultServerUrl(): string {
  if (Platform.OS === "web" && typeof window !== "undefined") {
    return `${window.location.protocol}//${window.location.hostname}:${BACKEND_PORT}`;
  }
  const hostUri = Constants.expoConfig?.hostUri;
  const host = hostUri?.split(":")[0];
  return `http://${host || "localhost"}:${BACKEND_PORT}`;
}

const DEFAULTS = (): Settings => ({ serverUrl: defaultServerUrl(), userId: "dev-user" });

interface SettingsContextValue {
  settings: Settings;
  loaded: boolean;
  api: Api;
  save: (next: Settings) => Promise<void>;
  reset: () => Promise<void>;
}

const SettingsContext = createContext<SettingsContextValue | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(DEFAULTS);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    AsyncStorage.getItem(STORAGE_KEY)
      .then((raw) => {
        if (raw) setSettings({ ...DEFAULTS(), ...JSON.parse(raw) });
      })
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, []);

  const save = useCallback(async (next: Settings) => {
    const clean = { serverUrl: next.serverUrl.trim().replace(/\/+$/, ""), userId: next.userId.trim() || "dev-user" };
    setSettings(clean);
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
  }, []);

  const reset = useCallback(async () => {
    setSettings(DEFAULTS());
    await AsyncStorage.removeItem(STORAGE_KEY);
  }, []);

  const api = useMemo(() => createApi(settings), [settings]);
  const value = useMemo(() => ({ settings, loaded, api, save, reset }), [settings, loaded, api, save, reset]);
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings() {
  const ctx = useContext(SettingsContext);
  if (!ctx) throw new Error("useSettings must be used inside <SettingsProvider>");
  return ctx;
}

export const useApi = () => useSettings().api;
