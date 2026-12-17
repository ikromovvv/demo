export interface ClipSession {
  token: string;
  wake: () => void;
}

export function isClipSessionCurrent(
  session: ClipSession | null,
  active: ClipSession | null,
  token: string | null,
): session is ClipSession {
  return session !== null && session === active && session.token === token;
}

export async function queueMissingClips(
  rounds: number[],
  current: () => boolean,
  needsClip: (round: number) => boolean,
  submit: (round: number) => Promise<string | null>,
): Promise<string | null> {
  for (const round of rounds) {
    if (!current()) return null;
    if (!needsClip(round)) continue;
    const error = await submit(round);
    if (!current()) return null;
    if (error) return error;
  }
  return null;
}
