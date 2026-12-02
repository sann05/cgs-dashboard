// Zerion positions for a visitor's wallets, asked with the visitor's own
// Zerion API key. Zerion answers browsers only from localhost, so the page
// asks this copy's /zerion/… and this function passes the request on. The copy
// has no key of its own: without the visitor's key it asks Zerion nothing.
// server.py does the same locally.
//
//   PUT    /zerion/key  {"key": "…"}   keep the key in a cookie of this browser
//   DELETE /zerion/key                 forget it
//   GET    /zerion/key                 {"set": true | false}
//   GET    /zerion/v1/wallets/{address}/positions/?…   passed on with the key
//
// The cookie is HttpOnly (page scripts cannot read the key back),
// SameSite=Strict and limited to /zerion/, so the browser sends it nowhere
// else. The key is not stored or logged here and never travels in a URL.
const KEY = /^[A-Za-z0-9_-]{16,128}$/;
const POSITIONS = /^\/zerion\/v1\/wallets\/0x[0-9a-fA-F]{40}\/positions\/?$/;
const KEPT = 400 * 86400;  // seconds; browsers keep a cookie 400 days at most

const json = (status, body, headers = {}) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store", ...headers } });

const keyOf = (request) => {
  const m = (request.headers.get("Cookie") || "").match(/(?:^|;\s*)zerion_key=([^;]*)/);
  return m && KEY.test(m[1]) ? m[1] : "";
};
const cookie = (url, key, maxAge) =>
  `zerion_key=${key}; Path=/zerion/; Max-Age=${maxAge}; HttpOnly; SameSite=Strict${url.protocol === "https:" ? "; Secure" : ""}`;

export async function onRequest({ request }) {
  const url = new URL(request.url);
  if (url.pathname === "/zerion/key") {
    if (request.method === "GET") return json(200, { set: Boolean(keyOf(request)) });
    if (request.method === "DELETE") return json(200, { set: false }, { "Set-Cookie": cookie(url, "", 0) });
    if (request.method !== "PUT") return json(405, { error: "method not allowed" });
    const key = String((await request.json().catch(() => null))?.key ?? "").trim();
    if (!KEY.test(key)) return json(400, { error: "not a Zerion API key" });
    return json(200, { set: true }, { "Set-Cookie": cookie(url, key, KEPT) });
  }
  if (request.method !== "GET" || !POSITIONS.test(url.pathname)) return json(404, { error: "not found" });
  const key = keyOf(request);
  if (!key) return json(401, { error: "no Zerion key in this browser" });
  let r;
  try {
    r = await fetch(`https://api.zerion.io${url.pathname.slice("/zerion".length)}${url.search}`, {
      headers: { Authorization: `Basic ${btoa(`${key}:`)}`, Accept: "application/json", "User-Agent": "cgs-dashboard" },
    });
  } catch (e) {
    return json(502, { error: e.message });
  }
  // RateLimit-Reset lets the page tell a spent daily quota from the one-a-second limit
  const headers = { "Content-Type": "application/json", "Cache-Control": "no-store" };
  for (const [k, v] of r.headers) if (/^ratelimit-|^retry-after$/i.test(k)) headers[k] = v;
  return new Response(r.body, { status: r.status, headers });
}
