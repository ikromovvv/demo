/** Refresh the existing profile when the credential changes and discard late responses. */
export function accountSession<T>(
  readToken: () => string | null,
  fetchAccount: () => Promise<T>,
  changeAccount: (account: T | null) => void,
  changeSession: () => void,
  onError?: () => void,
) {
  let revision = 0;
  let previousToken: string | null | undefined;
  return {
    refresh() {
      const token = readToken();
      if (token === previousToken) return;
      if (previousToken !== undefined) changeSession();
      previousToken = token;
      const request = ++revision;
      changeAccount(null);
      if (!token) return;
      fetchAccount().then((profile) => {
        if (request === revision) changeAccount(profile);
      }).catch(() => { if (request === revision) onError?.(); });
    },
    stop() {
      revision++;
    },
  };
}
