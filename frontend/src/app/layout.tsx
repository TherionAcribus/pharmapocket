import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { ACCENT_COLOR_INIT_SCRIPT } from "@/lib/accentColor";
import { AccentColorProvider } from "@/components/AccentColorProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import { QueryProvider } from "@/lib/queryClient";
import { fetchThumbOverridesForSsr } from "@/lib/thumbOverridesQuery";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "PharmaPocket",
  description: "Microlearning pharmaceutique : fiches courtes et révision espacée.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#008247" },
    { media: "(prefers-color-scheme: dark)", color: "#008247" },
  ],
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Lu ici, dans le layout racine, et pas dans chaque page : les vignettes
  // apparaissent dans le feed, la découverte, la bibliothèque, les packs et le
  // lecteur. La réponse est mise en cache par Next (voir
  // `fetchThumbOverridesForSsr`), donc cette attente n'est payée qu'une fois
  // par période de revalidation, pas à chaque requête.
  const thumbOverrides = await fetchThumbOverridesForSsr();

  return (
    <html lang="fr" suppressHydrationWarning>
      <head>
        {/* Pose la classe `dark` avant le premier rendu : sans elle, un
            utilisateur en mode sombre verrait un flash clair. Tout ce qui
            n'est pas « light »/« dark » est traité comme « système ». */}
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var m=localStorage.getItem("pp_theme");var d=m==="dark"||(m!=="light"&&window.matchMedia("(prefers-color-scheme: dark)").matches);if(d)document.documentElement.classList.add("dark")}catch(e){}`,
          }}
        />
        {/* Même chose pour la couleur d'accent : appliquée avant le premier
            rendu, sinon la page s'affiche en noir et blanc puis change de
            couleur à l'hydratation. Le contenu est sérialisé depuis
            `accentColor.ts` pour rester aligné sur la logique du module. */}
        <script
          dangerouslySetInnerHTML={{
            __html: ACCENT_COLOR_INIT_SCRIPT,
          }}
        />
      </head>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased`}
      >
        <QueryProvider initialThumbOverrides={thumbOverrides}>
          <ThemeProvider>
            <AccentColorProvider>{children}</AccentColorProvider>
          </ThemeProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
