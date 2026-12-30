import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY = 2_000_000;
const routes: Record<string, RegExp> = {
  GET: /^(health|v1\/(meta|materials(?:\/[\w-]+\/[\w-]+)?|simulations(?:\/[\w-]+)?|reports\/[\w-]+))$/,
  POST: /^(simulate|v1\/(simulate|wind\/sweep|materials|compare|reports))$/,
  DELETE: /^v1\/simulations\/[\w-]+$/,
};

function error(status: number, detail: string) {
  return NextResponse.json({ detail }, { status });
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const joined = path.join("/");
  if (path.some((part) => !/^[\w-]+$/.test(part)) || !routes[request.method]?.test(joined)) {
    return error(404, "Unknown simulation route.");
  }

  const base = (process.env.SIMULATION_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const target = joined === "health" || joined === "simulate" ? "/" + joined : "/api/" + joined;
  const headers = new Headers({ accept: request.headers.get("accept") || "application/json" });
  // Never forward a visitor’s cookies, auth headers or deployment token on redirect.
  const secret = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
  if (secret && base.startsWith("https://")) {
    headers.set("x-vercel-protection-bypass", secret);
  }

  const signal = AbortSignal.any([request.signal, AbortSignal.timeout(18000)]);
  try {
    let body: Blob | undefined;
    if (request.method === "POST") {
      if (Number(request.headers.get("content-length")) > MAX_BODY) {
        return error(413, "Request too large.");
      }
      const reader = request.body?.getReader();
      if (!reader) return error(400, "Expected a JSON body.");
      const chunks: BlobPart[] = [];
      let total = 0;
      const cancel = () => { void reader.cancel(); };
      signal.addEventListener("abort", cancel, { once: true });
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          total += value.byteLength;
          if (total > MAX_BODY) {
            await reader.cancel();
            return error(413, "Request too large.");
          }
          chunks.push(new Uint8Array(value));
        }
      } finally {
        signal.removeEventListener("abort", cancel);
      }
      headers.set("content-type", "application/json");
      body = new Blob(chunks);
    }

    const upstream = await fetch(base + target + request.nextUrl.search, {
      method: request.method, headers, body, cache: "no-store", redirect: "error", signal,
    });
    if (upstream.status === 401) return error(502, "Solver authentication failed.");
    const responseHeaders = new Headers({ "cache-control": "no-store" });
    for (const name of ["content-type", "retry-after"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new NextResponse(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return signal.aborted
      ? error(504, "Simulation request expired.")
      : error(502, "Cannot reach the simulation solver.");
  }
}

export const GET = proxy;
export const POST = proxy;
export const DELETE = proxy;
