/* Serves the films on Cloudflare. Safari and iPhones ask for a film in pieces and refuse to play one that
   only comes whole, and Cloudflare's own file server sends it whole. Everything else skips this file. */
export default {
  async fetch(request, env) {
    const whole = await env.ASSETS.fetch(new Request(request.url, { method: request.method === "HEAD" ? "HEAD" : "GET", headers: without(request.headers, "range") }));
    const headers = new Headers(whole.headers);
    headers.set("accept-ranges", "bytes");
    const asked = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("range") || ""), changed = request.headers.get("if-range");
    if (request.method !== "GET" || whole.status !== 200 || !asked || !(asked[1] || asked[2]) || (changed && changed !== headers.get("etag"))) return new Response(whole.body, { status: whole.status, headers });
    // Most browsers ask for "everything from the start", which can go straight through without being held in memory.
    const length = Number(headers.get("content-length"));
    if (asked[1] === "0" && !asked[2] && length) {
      headers.set("content-range", `bytes 0-${length - 1}/${length}`);
      return new Response(whole.body, { status: 206, headers });
    }
    const film = await whole.arrayBuffer(), size = film.byteLength;
    const from = asked[1] ? Number(asked[1]) : Math.max(0, size - Number(asked[2])), to = asked[1] && asked[2] ? Math.min(size - 1, Number(asked[2])) : size - 1;
    headers.delete("content-length");
    if (from >= size || from > to) { headers.set("content-range", `bytes */${size}`); return new Response(null, { status: 416, headers }); }
    headers.set("content-range", `bytes ${from}-${to}/${size}`);
    return new Response(film.slice(from, to + 1), { status: 206, headers });
  },
};

function without(headers, name) { const copy = new Headers(headers); copy.delete(name); return copy; }
