export function abbreviateId(id: string, visible = 8): string {
  if (id.length <= visible + 3) {
    return id;
  }

  return `${id.slice(0, visible)}…`;
}
