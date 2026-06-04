// Dedicated proxy for the agent's /chat endpoint.
// Replaces the next.config.js rewrite for this path ONLY, because multi-step
// reasoning turns (e.g. "Refund order N if delivered") can take 30s+ and the
// dev server's default rewrite proxy times out at ~30s -> ECONNRESET -> 500.
// A Node route handler lets us wait the full request (undici default 300s).
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300;

export async function POST(req: Request): Promise<Response> {
  const apiUrl = process.env.API_URL || "http://app:8000";
  const body = await req.text();

  const upstream = await fetch(`${apiUrl}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });

  const text = await upstream.text();
  return new Response(text, {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
