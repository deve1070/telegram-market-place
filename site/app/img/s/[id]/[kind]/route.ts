import { proxyImage } from "@/lib/imageProxy";

export async function GET(_req: Request, ctx: RouteContext<"/img/s/[id]/[kind]">) {
  const { id, kind } = await ctx.params;
  if (!/^\d{1,9}$/.test(id) || (kind !== "logo" && kind !== "cover")) return new Response(null, { status: 404 });
  return proxyImage(`/api/shops/${id}/${kind}`, { placeholder: kind === "logo" });
}
