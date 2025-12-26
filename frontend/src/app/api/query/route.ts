import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function getBackendUrl(): string {
  return process.env.BACKEND_URL || "http://localhost:8001";
}

export async function POST(req: Request) {
  const backendUrl = getBackendUrl();

  try {
    const contentType = req.headers.get("content-type") || "application/json";
    const bodyText = await req.text();

    const upstream = await fetch(`${backendUrl}/query`, {
      method: "POST",
      headers: {
        "content-type": contentType,
      },
      body: bodyText,
    });

    const upstreamContentType = upstream.headers.get("content-type") || "";

    if (upstreamContentType.includes("application/json")) {
      const json = await upstream.json();
      return NextResponse.json(json, { status: upstream.status });
    }

    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "content-type": upstreamContentType || "text/plain; charset=utf-8",
      },
    });
  } catch (e: any) {
    return NextResponse.json(
      {
        detail: `Upstream backend request failed (${backendUrl}): ${e?.message || String(e)}`,
      },
      { status: 502 },
    );
  }
}
