"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type CommentOut } from "@/lib/api";

/**
 * The site's comments (A5): fetched on open and again whenever the live stream says they
 * changed (`rev`), so a comment posted in one tab appears in the other.
 */
export function useComments(siteId: string, rev: number) {
  const [comments, setComments] = useState<CommentOut[]>([]);

  const load = useCallback(() => {
    api<CommentOut[]>(`/sites/${siteId}/comments`).then(setComments, () => {});
  }, [siteId]);
  useEffect(load, [load, rev]);

  const post = useCallback(
    async (sectionId: string, body: string) => {
      const made = await api<CommentOut>(`/sites/${siteId}/comments`, { method: "POST", json: { section_id: sectionId, body } });
      setComments((cs) => [...cs.filter((c) => c.id !== made.id), made]);
    },
    [siteId],
  );
  const resolve = useCallback(
    async (id: string) => {
      setComments((cs) => cs.map((c) => (c.id === id ? { ...c, resolved: true } : c)));
      await api(`/sites/${siteId}/comments/${id}/resolve`, { method: "POST" }).catch(load);
    },
    [siteId, load],
  );
  /** Open comments per section: the canvas pins and the layers counts. */
  const open = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const c of comments) if (!c.resolved) counts[c.section_id] = (counts[c.section_id] ?? 0) + 1;
    return counts;
  }, [comments]);

  return { comments, open, post, resolve };
}
