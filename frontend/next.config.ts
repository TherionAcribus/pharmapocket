import type { NextConfig } from "next";

/**
 * Origines autorisées pour les images optimisées par Next : le backend de dev
 * plus, si elles sont configurées au moment du build, les origines de l'API et
 * des médias — c'est ce qui permet aux vignettes/couvertures servies par
 * Django de passer l'optimizer en production.
 */
function backendImagePatterns(): NonNullable<
  NonNullable<NextConfig["images"]>["remotePatterns"]
> {
  const patterns: NonNullable<NonNullable<NextConfig["images"]>["remotePatterns"]> = [
    { protocol: "http", hostname: "localhost", port: "8000", pathname: "/**" },
    { protocol: "http", hostname: "127.0.0.1", port: "8000", pathname: "/**" },
    { protocol: "http", hostname: "192.168.86.41", port: "8000", pathname: "/**" },
  ];

  for (const envVar of ["NEXT_PUBLIC_API_BASE_URL", "NEXT_PUBLIC_MEDIA_BASE"] as const) {
    const raw = process.env[envVar]?.trim();
    if (!raw) continue;
    try {
      const url = new URL(raw);
      const protocol = url.protocol.replace(":", "");
      if (protocol !== "http" && protocol !== "https") continue;
      patterns.push({
        protocol,
        hostname: url.hostname,
        ...(url.port ? { port: url.port } : {}),
        pathname: "/**",
      });
    } catch {
      // Variable malformée : on l'ignore plutôt que de casser le build.
    }
  }

  return patterns;
}

const nextConfig: NextConfig = {
  /* config options here */
  reactCompiler: true,
  // Autorise les requêtes dev depuis l’IP du poste et l’IP réseau du container
  allowedDevOrigins: [
    "http://192.168.86.41:3000",
    "http://10.5.0.2:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
  ],
  images: {
    // En prod Node, tu peux laisser l’optimizer actif (comportement Next par défaut).
    // Mets à true si tu veux le désactiver pour simplifier (ex: médias déjà optimisés).
    unoptimized: false,
    remotePatterns: backendImagePatterns(),
  },
};

export default nextConfig;
