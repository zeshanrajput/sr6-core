const RAW_BASE = import.meta.env.BASE_URL || '/';
const BASE = RAW_BASE.replace(/\/$/, '');

/**
 * Prefix root-relative paths with Astro's configured `base` (`/sr6-core`)
 * so links and static assets resolve under GitHub Pages subpath hosting.
 */
export function withBase(path: string | undefined | null): string {
  if (!path) return BASE ? `${BASE}/` : '/';
  if (/^(?:https?:|mailto:|tel:|#|data:)/i.test(path)) return path;
  if (!path.startsWith('/')) return path;
  if (!BASE) return path;
  if (path === BASE || path.startsWith(`${BASE}/`)) return path;
  return `${BASE}${path}`;
}
