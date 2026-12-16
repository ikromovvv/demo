export type FriendSession = { signedIn: boolean; revision: number; isCurrent: () => boolean };

/** Each account change revokes the previous page's callbacks before React remounts it. */
export function watchFriendSession(readToken: () => string | null, publish: (session: FriendSession) => void) {
  let token: string | null | undefined;
  let revoke = () => {};
  let revision = 0;
  return {
    sync(force = false) {
      const next = readToken();
      if (!force && token === next) return;
      token = next;
      revoke();
      let active = true;
      revoke = () => { active = false; };
      publish({ signedIn: !!next, revision: ++revision, isCurrent: () => active && readToken() === next });
    },
    dispose() { revoke(); },
  };
}
