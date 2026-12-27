import { API_URL } from "@/lib/api";

export async function GET() {
  const res = await fetch(`${API_URL}/api/watchlist`);
  return Response.json(await res.json(), { status: res.status });
}
