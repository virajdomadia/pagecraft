import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import { FLUSH_MS, fromBase64, storageKey, toBase64, UpdateQueue, type SendResult } from "@/lib/doc/persistence";

class MemoryStore {
  data = new Map<string, string>();
  getItem(k: string) {
    return this.data.get(k) ?? null;
  }
  setItem(k: string, v: string) {
    this.data.set(k, v);
  }
  removeItem(k: string) {
    this.data.delete(k);
  }
  key(i: number) {
    return [...this.data.keys()][i] ?? null;
  }
  get length() {
    return this.data.size;
  }
}

const saved = (store: MemoryStore, siteId: string) => [...store.data.keys()].filter((k) => k.startsWith(`pc:queue:${siteId}:`));

function edits(n: number): { doc: Y.Doc; updates: Uint8Array[] } {
  const doc = new Y.Doc();
  const updates: Uint8Array[] = [];
  doc.on("update", (u: Uint8Array) => updates.push(u));
  const text = doc.getText("t");
  for (let i = 0; i < n; i++) text.insert(text.length, String(i));
  return { doc, updates };
}

function replay(base64s: string[]): string {
  const doc = new Y.Doc();
  for (const b of base64s) Y.applyUpdate(doc, fromBase64(b));
  return doc.getText("t").toString();
}

describe("UpdateQueue", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("batches a burst of updates into one merged POST after FLUSH_MS", async () => {
    const sent: string[] = [];
    const store = new MemoryStore();
    const q = new UpdateQueue("site1", async (b) => (sent.push(b), "ok"), store, "u1");
    const { updates } = edits(5);
    updates.forEach((u) => q.push(u));
    expect(q.getStatus()).toBe("saving");
    expect(saved(store, "site1")).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(FLUSH_MS - 1);
    expect(sent).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(1);
    expect(sent).toHaveLength(1);
    expect(replay(sent)).toBe("01234");
    expect(q.getStatus()).toBe("saved");
    expect(saved(store, "site1")).toHaveLength(0);
  });

  it("keeps the batch when offline, shows Offline, and retries with backoff", async () => {
    const results: SendResult[] = ["retry", "retry", "ok"];
    const sent: string[] = [];
    const statuses: string[] = [];
    const q = new UpdateQueue("s", async (b) => (sent.push(b), results.shift()!), new MemoryStore(), "u1");
    q.subscribe((s) => statuses.push(s));
    const { updates } = edits(2);
    updates.forEach((u) => q.push(u));
    await vi.advanceTimersByTimeAsync(FLUSH_MS);
    expect(q.getStatus()).toBe("offline");
    q.push(edits(1).updates[0]); // typing continues while offline
    await vi.advanceTimersByTimeAsync(1000);
    await vi.advanceTimersByTimeAsync(2000);
    expect(sent).toHaveLength(3);
    expect(q.getStatus()).toBe("saved");
    expect(statuses).toEqual(["saving", "offline", "saved"]);
    expect(q.hasPending()).toBe(false);
  });

  it("restores what an earlier tab left in localStorage and re-sends it", async () => {
    const store = new MemoryStore();
    const { doc, updates } = edits(3);
    store.setItem(`${storageKey("s", "u1")}:old`, toBase64(Y.mergeUpdates(updates)));
    const sent: string[] = [];
    const q = new UpdateQueue("s", async (b) => (sent.push(b), "ok"), store, "u1");
    const restored = q.restore();
    expect(restored).not.toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(replay(sent)).toBe(doc.getText("t").toString());
    expect(saved(store, "s")).toHaveLength(0);
  });

  it("never re-sends another user's saved edits (a teammate tab, another account on this browser)", async () => {
    const store = new MemoryStore();
    const offline = async (): Promise<SendResult> => "retry";
    const rohan = new UpdateQueue("s", offline, store, "rohan");
    const doc = new Y.Doc();
    doc.on("update", (u: Uint8Array) => rohan.push(u));
    doc.getText("t").insert(0, "Rohan's edit");
    store.setItem("pc:queue:s:legacy1", toBase64(Y.encodeStateAsUpdate(doc))); // written before keys carried the user
    const sent: string[] = [];
    const deepa = new UpdateQueue("s", async (x) => (sent.push(x), "ok"), store, "deepa");
    expect(deepa.restore()).toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    expect(sent).toHaveLength(0);
    expect(saved(store, "s")).toHaveLength(2); // still there for Rohan's next load
    rohan.dispose();
  });

  it("two tabs on one site keep separate saved queues, and a reload restores both", async () => {
    const store = new MemoryStore();
    const offline = async (): Promise<SendResult> => "retry";
    const a = new UpdateQueue("s", offline, store, "u1");
    const b = new UpdateQueue("s", offline, store, "u1");
    const docA = new Y.Doc();
    const docB = new Y.Doc();
    docA.on("update", (u: Uint8Array) => a.push(u));
    docB.on("update", (u: Uint8Array) => b.push(u));
    docA.getText("t").insert(0, "from A ");
    docB.getText("t").insert(0, "from B ");
    expect(saved(store, "s")).toHaveLength(2);
    a.dispose();
    b.dispose();

    const sent: string[] = [];
    const c = new UpdateQueue("s", async (x) => (sent.push(x), "ok"), store, "u1");
    expect(c.restore()).not.toBeNull();
    await vi.advanceTimersByTimeAsync(0);
    const text = replay(sent);
    expect(text).toContain("from A");
    expect(text).toContain("from B");
    expect(saved(store, "s")).toHaveLength(0);
  });

  it("drain() resolves once the server has everything (publish waits on it)", async () => {
    const q = new UpdateQueue("s", async () => "ok", new MemoryStore(), "u1");
    q.push(edits(1).updates[0]);
    const done = q.drain();
    await vi.advanceTimersByTimeAsync(0);
    await expect(done).resolves.toBe(true);
  });

  it("a fatal answer (lost access) stops retrying and reports an error", async () => {
    const send = vi.fn(async (): Promise<SendResult> => "fatal");
    const q = new UpdateQueue("s", send, new MemoryStore(), "u1");
    q.push(edits(1).updates[0]);
    await vi.advanceTimersByTimeAsync(FLUSH_MS);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(send).toHaveBeenCalledTimes(1);
    expect(q.getStatus()).toBe("error");
  });

  it("a rejected batch (413/422/409) is dropped, not retried forever or restored on reload", async () => {
    const store = new MemoryStore();
    const send = vi.fn(async (): Promise<SendResult> => "rejected");
    const q = new UpdateQueue("s", send, store, "u1");
    const { updates } = edits(2);
    q.push(updates[0]);
    await vi.advanceTimersByTimeAsync(FLUSH_MS);
    q.push(updates[1]);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(send).toHaveBeenCalledTimes(1);
    expect(q.getStatus()).toBe("error");
    expect(saved(store, "s")).toHaveLength(0);
    expect(q.hasPending()).toBe(false);
  });

  it("never merges more than one request's worth (the API caps a batch at 256 KB)", async () => {
    const sizes: number[] = [];
    const q = new UpdateQueue("s", async (b) => (sizes.push(fromBase64(b).length), "ok"), new MemoryStore(), "u1");
    const doc = new Y.Doc();
    doc.on("update", (u: Uint8Array) => q.push(u));
    for (let i = 0; i < 6; i++) doc.getText("t").insert(0, "x".repeat(60_000));
    await vi.advanceTimersByTimeAsync(5_000);
    expect(sizes.length).toBeGreaterThan(1);
    expect(Math.max(...sizes)).toBeLessThanOrEqual(256 * 1024);
    expect(q.getStatus()).toBe("saved");
    q.dispose();
    doc.destroy();
  });

  it("base64 round-trips large updates", () => {
    const bytes = new Uint8Array(200_000).map((_, i) => i % 256);
    expect(fromBase64(toBase64(bytes))).toEqual(bytes);
  });
});
