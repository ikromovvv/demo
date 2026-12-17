export const MOBILE_PUSH_PATH = "/auth/push/mobile";
export const MOBILE_PUSH_CHANNEL = "demolens";

export type PushStatus = { enabled: boolean; subscribed: boolean };
type Permission = { granted: boolean; canAskAgain: boolean; ios?: { status: number } };

function allowsNotifications(permission: Permission, provisionalIos: number) {
  return permission.granted || permission.ios?.status === provisionalIos;
}

export function pushProjectId(...values: unknown[]) {
  return values.find((value): value is string =>
    typeof value === "string" && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value));
}

export function pushStatus(value: unknown): PushStatus {
  if (value && typeof value === "object" && "enabled" in value && "subscribed" in value
    && typeof value.enabled === "boolean" && typeof value.subscribed === "boolean") {
    return { enabled: value.enabled, subscribed: value.subscribed };
  }
  throw new Error("Invalid push configuration");
}

type NativePushDependencies = {
  setupChannel: () => Promise<unknown>;
  readPermission: () => Promise<Permission>;
  askPermission: () => Promise<Permission>;
  getToken: () => Promise<string>;
  provisionalIos: number;
  isCurrent: () => boolean;
};

export async function prepareNativePush({
  setupChannel, readPermission, askPermission, getToken, provisionalIos, isCurrent,
}: NativePushDependencies) {
  if (!isCurrent()) return { state: "cancelled" } as const;
  await setupChannel();
  if (!isCurrent()) return { state: "cancelled" } as const;
  let permission = await readPermission();
  if (!isCurrent()) return { state: "cancelled" } as const;
  if (!allowsNotifications(permission, provisionalIos) && permission.canAskAgain) {
    permission = await askPermission();
    if (!isCurrent()) return { state: "cancelled" } as const;
  }
  if (!allowsNotifications(permission, provisionalIos)) {
    return { state: "denied", canAskAgain: permission.canAskAgain } as const;
  }
  const token = await getToken();
  return isCurrent() ? { state: "ready", token } as const : { state: "cancelled" } as const;
}
