import { getApiBaseUrl } from "@/lib/api/client";

/**
 * Résout une URL de média servie par le backend (typiquement relative, ex.
 * `/media/images/x.jpg`) en URL absolue. Les URLs déjà absolues sont
 * retournées telles quelles.
 *
 * `NEXT_PUBLIC_MEDIA_BASE` prime quand les médias sont servis depuis une
 * origine dédiée ; sinon c'est `getApiBaseUrl()` qui décide, avec le même
 * repli de dev que les appels API.
 */
export function mediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  if (/^https?:\/\//i.test(url)) return url;

  let base = process.env.NEXT_PUBLIC_MEDIA_BASE?.trim() ?? "";
  if (!base) {
    try {
      base = getApiBaseUrl();
    } catch {
      // Sans origine configurée, mieux vaut une URL relative cassée qu'un
      // rendu qui lève : l'écran reste utilisable, l'image non.
      return url;
    }
  }

  return `${base.replace(/\/+$/, "")}${url.startsWith("/") ? "" : "/"}${url}`;
}
