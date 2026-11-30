// EDI FlightBoard — tiny CORS relay (only needed for Samsung/Tizen or a web browser).
// The Fire TV app does NOT need this.
//
// Deploy free: dash.cloudflare.com → Workers & Pages → Create → "Hello World" worker
// → Edit code → paste this file → Deploy. Your URL will look like
//   https://edi-proxy.<you>.workers.dev
// Then set in web/index.html:  var CORS_PROXY = "https://edi-proxy.<you>.workers.dev/?url=";
//
// Only the three flight-data hosts are allowed, so it can't be abused as an open proxy.

const ALLOWED = ["api.adsb.lol", "api.airplanes.live", "api.adsbdb.com"];

export default {
  async fetch(request) {
    const cors = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, OPTIONS",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });

    const target = new URL(request.url).searchParams.get("url");
    let host;
    try { host = new URL(target).hostname; } catch (e) { host = ""; }
    if (!target || !target.startsWith("https://") || !ALLOWED.includes(host)) {
      return new Response("Not allowed", { status: 403, headers: cors });
    }

    const upstream = await fetch(target, {
      headers: { "User-Agent": "EDI-FlightBoard-TV/1.0 (CORS relay)", "Accept": "application/json" },
      cf: { cacheTtl: host === "api.adsbdb.com" ? 3600 : 5 },
    });
    const body = await upstream.text();
    return new Response(body, {
      status: upstream.status,
      headers: { ...cors, "Content-Type": "application/json" },
    });
  },
};
