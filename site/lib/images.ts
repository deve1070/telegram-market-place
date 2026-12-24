/**
 * Pictures are served from this site's own /img routes, which fetch them from the bot once and let Vercel's CDN keep
 * them (s-maxage), so visitors never load the bot directly and the bot sends each picture about once a day.
 */

export const productPhoto = (id: number) => `/img/p/${id}`;

/** A bot path such as /api/shops/3/logo?v=abc (from the shop JSON) as this site's address. */
export function shopImage(botPath: string | null): string | null {
  const m = botPath?.match(/^\/api\/shops\/(\d+)\/(logo|cover)(\?v=[\w-]+)?$/);
  return m ? `/img/s/${m[1]}/${m[2]}${m[3] ?? ""}` : null;
}
