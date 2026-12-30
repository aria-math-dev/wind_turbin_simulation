import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function resolveUpstream(pathSegments: string[], search: string): string {
  const base = (process.env.SIMULATION_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const joined = pathSegments.join("/");
  // Map /api/health -> /health, /api/simulate -> /simulate, /api/v1/* -> /api/v1/*
  const targetPath =
    joined === "health" || joined === "simulate" ? `/${joined}` : `/api/${joined}`;
  return `${base}${targetPath}${search}`;
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const upstreamUrl = resolveUpstream(path, request.nextUrl.search);

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const accept = request.headers.get("accept");
  if (accept) headers.set("accept", accept);

  // Support Vercel Deployment Protection bypass when backend is on a protected Vercel URL.
  const bypassSecret = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
  if (bypassSecret) {
    headers.set("x-vercel-protection-bypass", bypassSecret);
    headers.set("x-vercel-set-bypass-cookie", "false");
  }

  try {
    const body =
      request.method === "GET" || request.method === "HEAD"
        ? undefined
        : await request.arrayBuffer();

    const upstream = await fetch(upstreamUrl, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
    });

    if (upstream.status === 401) {
      return NextResponse.json(
        {
          detail:
            "Upstream solver returned HTTP 401. Disable Deployment Protection on the backend or set VERCEL_AUTOMATION_BYPASS_SECRET.",
        },
        { status: 502 },
      );
    }

    const resHeaders = new Headers();
    const resType = upstream.headers.get("content-type");
    if (resType) resHeaders.set("content-type", resType);
    resHeaders.set("cache-control", "no-store");

    return new NextResponse(await upstream.arrayBuffer(), {
      status: upstream.status,
      headers: resHeaders,
    });
  } catch {
    return NextResponse.json(
      {
        detail:
          "Cannot reach simulation solver. Check SIMULATION_API_URL in environment settings.",
      },
      { status: 502 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const DELETE = proxy;
export const PUT = proxy;
export const PATCH = proxy;
