// Reads a nutrition label photo for the Food tab and returns per-100 g macros. Needs the Bearer token (GYM_TOKEN) and
// an Anthropic key: ANTHROPIC_API_KEY set on the site, or injected by Netlify AI Gateway on credit-based plans.
// The phone shows the result in editable fields; nothing is logged until the user taps Add.
import Anthropic from "@anthropic-ai/sdk";
import { timingSafeEqual } from "node:crypto";

const MODEL = Netlify.env.get("LABEL_MODEL") || "claude-sonnet-5-5";
const PROMPT = `This is a photo of a food product's nutrition label (usually Spanish: "Valor energético", "Grasas", "Hidratos de carbono", "Proteínas"; may also show the product name).
Return ONLY a JSON object, no prose:
{"name": string|null, "per100": {"kcal": number, "p": number, "c": number, "f": number}|null, "pack_g": number|null, "basis": "100g"|"serving_converted"|"unreadable", "notes": string}
Rules:
- per100 = values per 100 g (or 100 ml). Use the "por 100 g" column, never "por ración" unless that is all there is; then convert using the serving size and set basis "serving_converted".
- kcal: use the kcal figure, not kJ. If only kJ is shown, divide by 4.184.
- c = total carbohydrates (hidratos de carbono), not "de los cuales azúcares". f = total fat (grasas), not saturated.
- If a value is unreadable, set per100 to null and basis "unreadable", and say what is missing in notes.
- name: product name if visible, short. pack_g: net weight if visible.`;

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

function authorised(req) {
  const token = Netlify.env.get("GYM_TOKEN");
  if (!token) return false;
  const got = Buffer.from(req.headers.get("authorization") || "");
  const want = Buffer.from(`Bearer ${token}`);
  return got.length === want.length && timingSafeEqual(got, want);
}

export default async (req) => {
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  if (!authorised(req)) return json({ error: "Key rejected: open the setup link again." }, 401);
  if (!process.env.ANTHROPIC_API_KEY) return json({ error: "Label reading is not set up (no ANTHROPIC_API_KEY on the site)." }, 503);

  let body;
  try { body = await req.json(); } catch { return json({ error: "Bad request body." }, 400); }
  const { image, mediaType = "image/jpeg" } = body || {};
  if (typeof image !== "string" || image.length < 1000) return json({ error: "No image received." }, 400);
  if (image.length > 5_000_000) return json({ error: "Image too large." }, 413);
  if (!["image/jpeg", "image/png", "image/webp"].includes(mediaType)) return json({ error: "Unsupported image type." }, 415);

  let text;
  try {
    const msg = await new Anthropic().messages.create({
      model: MODEL, max_tokens: 400,
      messages: [{ role: "user", content: [
        { type: "image", source: { type: "base64", media_type: mediaType, data: image } },
        { type: "text", text: PROMPT },
      ] }],
    });
    text = msg.content.filter(b => b.type === "text").map(b => b.text).join("");
  } catch (e) {
    return json({ error: `Model call failed (${e.status || "network"}).` }, 502);
  }

  const m = text.match(/\{[\s\S]*\}/);
  let out;
  try { out = JSON.parse(m ? m[0] : ""); } catch { return json({ error: "Could not read the label." }, 422); }
  const v = out.per100;
  if (v) {
    const ok = ["kcal", "p", "c", "f"].every(k => Number.isFinite(+v[k]) && +v[k] >= 0) && v.kcal <= 950 && v.p <= 100 && v.c <= 100 && v.f <= 100;
    if (!ok) { out.per100 = null; out.basis = "unreadable"; out.notes = (out.notes || "") + " Values were out of range."; }
    else {
      const est = 4 * v.p + 4 * v.c + 9 * v.f;
      if (v.kcal > 20 && Math.abs(est - v.kcal) / v.kcal > 0.25) out.notes = (out.notes ? out.notes + " " : "") + `Check: the macros add up to ~${Math.round(est)} kcal, the label says ${Math.round(v.kcal)}.`;
    }
  }
  return json(out);
};

export const config = { path: "/api/label" };
