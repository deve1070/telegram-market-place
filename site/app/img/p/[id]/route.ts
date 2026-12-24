import { proxyImage } from "@/lib/imageProxy";

export async function GET(_req: Request, ctx: RouteContext<"/img/p/[id]">) {
  const { id } = await ctx.params;
  if (!/^\d{1,9}$/.test(id)) return new Response(null, { status: 404 });
  return proxyImage(`/api/photos/${id}`, { placeholder: true });
}
