interface CredentialClient {
  token: string | null;
}

export function isSessionToken(token: unknown): token is string {
  return typeof token === "string" && /^[!-~]+$/.test(token);
}

export function createSessionGuard<Client extends CredentialClient>() {
  let current: Client | null = null;

  return {
    hasSession() {
      return current !== null;
    },
    replace(next: Client | null) {
      if (current && current !== next) current.token = null;
      current = next;
    },
    isCurrent(client: Client, token: string | null) {
      return token !== null && current === client && client.token === token;
    },
  };
}
