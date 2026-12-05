// The phone app's Food tab: one JSON document (targets, saved foods, entries per day). GET / PUT with the same
// Bearer token as the workout inbox (Netlify env GYM_TOKEN). The phone keeps the last-written copy by `updated`.
// Each PUT also overwrites that day's `backup-YYYY-MM-DD`, so a bad write can be undone from the day before.
import { getStore } from "@netlify/blobs";
import { timingSafeEqual } from "node:crypto";

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

function authorised(req) {
  const token = Netlify.env.get("GYM_TOKEN");
  if (!token) return false;
  const got = Buffer.from(req.headers.get("authorization") || "");
  const want = Buffer.from(`Bearer ${token}`);
  return got.length === want.length && timingSafeEqual(got, want);
}

export default async (req) => {
  if (!authorised(req)) return json({ error: "unauthorised" }, 401);
  const store = getStore("food-log");
  if (req.method === "GET") return json((await store.get("current", { type: "json" })) || {});
  if (req.method === "PUT") {
    const text = await req.text();
    if (text.length > 2_000_000) return json({ error: "too large" }, 413);
    let d;
    try { d = JSON.parse(text); } catch { return json({ error: "not JSON" }, 400); }
    if (!d || typeof d.days !== "object" || typeof d.foods !== "object" || typeof d.targets !== "object") return json({ error: "bad food log" }, 400);
    await store.setJSON("current", d);
    await store.setJSON("backup-" + new Date().toISOString().slice(0, 10), d);
    return json({ ok: true });
  }
  return json({ error: "method not allowed" }, 405);
};

export const config = { path: "/api/food" };
