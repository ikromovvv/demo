/* The sign-in token lives in the system keychain / keystore. On the web preview (development only) there is none, so it is kept
   in memory and lost on reload. */
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

const memory = new Map<string, string>();
const native = Platform.OS !== "web";

export const load = async (key: string): Promise<string | null> => (native ? SecureStore.getItemAsync(key) : memory.get(key) ?? null);
export const save = async (key: string, value: string): Promise<void> => { if (native) await SecureStore.setItemAsync(key, value); else memory.set(key, value); };
export const drop = async (key: string): Promise<void> => { if (native) await SecureStore.deleteItemAsync(key); else memory.delete(key); };
