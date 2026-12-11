/**
 * What an admin page or a link asks of the person (decision 0097): one
 * permission's key, or any one of several, for a page whose sections each
 * need their own. The page then draws each section for its own permission;
 * opening it grants nothing, since every API route keeps its own access.
 */

/** One permission's key, or any one of several: a page whose sections each need their own (decision 0097). */
export type Permission = string | { anyOf: readonly string[] };

/** Whether someone who holds the keys `can` answers true for passes `permission`; none given passes. */
export function holds(can: (key: string) => boolean, permission: Permission | undefined): boolean {
  if (permission === undefined) return true;
  if (typeof permission === "string") return can(permission);
  return permission.anyOf.some((key) => can(key));
}

/** Whether `value` is a permission a route or a link may name: a key, or an `anyOf` of two or more different keys. */
export function isPermission(value: unknown): value is Permission {
  if (typeof value === "string") return value !== "";
  if (typeof value !== "object" || value === null || !("anyOf" in value)) return false;
  if (!Array.isArray(value.anyOf)) return false;
  // Array.from makes a sparse array's holes undefined, which `every` would skip (CodeRabbit on #242).
  const keys: unknown[] = Array.from(value.anyOf as unknown[]);
  return keys.length >= 2 && keys.every((key) => typeof key === "string" && key !== "") && new Set(keys).size === keys.length;
}

/** What the start's error and a loaded link's warning say a permission must be. */
export const PERMISSION_SHAPE = "one permission's key, or anyOf two or more different permissions";
