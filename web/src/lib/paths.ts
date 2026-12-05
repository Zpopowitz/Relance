/** Map a contract path such as output/briefs/CPS25051.md to a public URL. */
export function outputUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  let path = value.trim().replace(/\\/g, "/");
  if (!path || path.toLowerCase() === "null") return null;
  if (/^https?:\/\//i.test(path)) return path;
  path = path.replace(/^\/+/, "");
  if (path.startsWith("output/")) path = `data/${path.slice("output/".length)}`;
  else if (!path.startsWith("data/")) path = `data/${path}`;
  return `/${path}`;
}
