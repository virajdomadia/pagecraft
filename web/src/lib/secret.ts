import { timingSafeEqual } from "node:crypto";

/** The API's calls into web (revalidate, export) carry REVALIDATE_SECRET; compared in constant time. */
export function secretOk(secret: unknown): boolean {
  const expected = process.env.REVALIDATE_SECRET;
  if (!expected || typeof secret !== "string") return false;
  const a = Buffer.from(secret);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}
