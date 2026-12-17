// Match the account username alphabet and exclude URL dot segments.
function isPlayerName(name: string): boolean {
  return Boolean(name) && name !== "." && name !== ".." && !/[^\p{L}\p{N}_.@+-]/u.test(name) && [...name].length <= 150;
}

export function playerProfilePath(query: string): string | null {
  const name = query.trim();
  return isPlayerName(name) ? `/players/${encodeURIComponent(name)}` : null;
}

export function playerNameFromSegment(segment: string): string | null {
  try {
    const name = decodeURIComponent(segment);
    return isPlayerName(name) ? name : null;
  } catch {
    return null;
  }
}
