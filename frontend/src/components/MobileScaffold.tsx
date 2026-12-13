"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Clock as ClockIcon,
  Compass as CompassIcon,
  Cross as CrossIcon,
  Home as HomeIcon,
  Image as ImageIcon,
  Layers as LayersIcon,
  Package as PackageIcon,
  LogIn as LogInIcon,
  LogOut as LogOutIcon,
  Menu as MenuIcon,
  Settings as SettingsIcon,
  User as UserIcon,
  UserPlus as UserPlusIcon,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { EXPLORE_HOME, exploreSections, isExplorePath } from "@/components/ExploreTabs";
import { authLogout } from "@/lib/api/auth";
import { useTaxonomyTree } from "@/lib/queries/content";
import { resetSessionCache, useMe } from "@/lib/queries/session";
import { useSrsCounts } from "@/lib/queries/srs";
import { availableCount, formatDueCount, REVIEW_DEFAULT_SCOPE } from "@/lib/review";
import { ensureProgressSyncLoop, setProgressSyncEnabled } from "@/lib/progressSync";
import type { TaxonomyNode } from "@/lib/types";
import { useQueryClient } from "@tanstack/react-query";

type TabItem = {
  href: string;
  label: string;
  Icon: React.ComponentType<{ className?: string }>;
  /** Autres routes qui doivent allumer cet onglet. */
  isActive?: (pathname: string) => boolean;
};

/** Onglet porteur du compteur de révisions dues. */
const REVIEW_HREF = "/review";

/**
 * Barre du bas : 5 onglets max. « Explorer » regroupe les trois façons de
 * trouver du contenu (dose du jour, bibliothèque, packs), qui se partagent une
 * sous-navigation (voir `ExploreTabs`). Admin reste dans le menu burger.
 */
const tabs: TabItem[] = [
  { href: "/", label: "Accueil", Icon: HomeIcon },
  { href: EXPLORE_HOME, label: "Explorer", Icon: CompassIcon, isActive: isExplorePath },
  { href: "/cards", label: "Mes cartes", Icon: LayersIcon },
  { href: REVIEW_HREF, label: "À revoir", Icon: ClockIcon },
];

/** Menu burger : la liste complète, sous-sections d'Explorer comprises. */
const menuLinks: TabItem[] = [
  { href: "/", label: "Accueil", Icon: HomeIcon },
  ...exploreSections,
  { href: "/cards", label: "Mes cartes", Icon: LayersIcon },
  { href: REVIEW_HREF, label: "À revoir", Icon: ClockIcon },
];

type Taxonomy = "pharmacologie" | "maladies" | "classes";

function isActivePath(pathname: string, tab: TabItem) {
  if (tab.isActive) return tab.isActive(pathname);
  return pathname === tab.href || pathname.startsWith(`${tab.href}/`);
}

function TaxonomyTreeNav({
  nodes,
  depth = 0,
  onSelect,
}: {
  nodes: TaxonomyNode[];
  depth?: number;
  onSelect: (id: number) => void;
}) {
  return (
    <div className="space-y-1">
      {nodes.map((n) => (
        <div key={n.id} className="space-y-1">
          <SheetClose asChild>
            <button
              type="button"
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm hover:bg-accent",
                depth ? "text-muted-foreground" : ""
              )}
              style={{ paddingLeft: `${12 + depth * 12}px` }}
              onClick={() => onSelect(n.id)}
            >
              <span className="truncate">{n.name}</span>
            </button>
          </SheetClose>
          {n.children?.length ? (
            <TaxonomyTreeNav nodes={n.children} depth={depth + 1} onSelect={onSelect} />
          ) : null}
        </div>
      ))}
    </div>
  );
}

export function MobileScaffold({
  title,
  headerRight,
  children,
  contentClassName,
}: {
  title: string;
  headerRight?: React.ReactNode;
  children: React.ReactNode;
  contentClassName?: string;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [taxonomy, setTaxonomy] = React.useState<Taxonomy>("pharmacologie");
  const { data: tree, isPending: loadingTree } = useTaxonomyTree(taxonomy);

  const { data: me } = useMe();
  const currentUserEmail = me?.email || null;
  const currentUserIsStaff = Boolean(me?.is_staff);

  // Le moteur de rétention d'un SRS, c'est de savoir combien de cartes
  // attendent : on le montre en permanence sur l'onglet, avec le scope par
  // défaut de la page /review pour que les deux chiffres coïncident.
  const { data: srsCounts } = useSrsCounts({ scope: REVIEW_DEFAULT_SCOPE }, Boolean(currentUserEmail));
  const dueCount = availableCount(srsCounts);

  React.useEffect(() => {
    ensureProgressSyncLoop();
    setProgressSyncEnabled(Boolean(currentUserEmail));
  }, [currentUserEmail]);

  const goToTaxonomy = (t: Taxonomy) => {
    setTaxonomy(t);
    router.push(`/library?taxonomy=${encodeURIComponent(t)}&scope=subtree`);
  };

  const goToNode = (id: number) => {
    router.push(
      `/library?taxonomy=${encodeURIComponent(taxonomy)}&node=${encodeURIComponent(
        String(id)
      )}&scope=subtree`
    );
  };

  return (
    <div className="min-h-dvh bg-background md:pl-60">
      <nav
        aria-label="Navigation principale"
        className="hidden md:flex fixed inset-y-0 left-0 z-20 w-60 flex-col border-r bg-background"
      >
        <div className="flex items-center gap-2 px-4 py-4">
          <CrossIcon className="size-5 text-primary-text" />
          <span className="text-sm font-semibold">PharmaPocket</span>
        </div>

        <div className="flex flex-col gap-1">
          {tabs.map((tab) => {
            const active = isActivePath(pathname, tab);
            const badge = tab.href === REVIEW_HREF && dueCount > 0 ? dueCount : 0;
            return (
              <Link
                key={tab.href}
                href={tab.href}
                className={cn(
                  "mx-2 flex items-center gap-3 rounded-md px-3 py-2 text-sm",
                  active
                    ? "bg-accent text-primary-text font-medium"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground"
                )}
                aria-current={active ? "page" : undefined}
                aria-label={badge ? `${tab.label} (${badge} à revoir)` : undefined}
              >
                <tab.Icon className="size-4" />
                <span className="truncate">{tab.label}</span>
                {badge ? (
                  <span
                    aria-hidden="true"
                    className="ml-auto rounded-full bg-primary px-2 py-0.5 text-[10px] font-semibold leading-4 text-primary-foreground"
                  >
                    {formatDueCount(badge)}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </div>
      </nav>

      <header className="sticky top-0 z-20 border-b bg-background/80 backdrop-blur">
        <div className="relative mx-auto flex h-12 w-full max-w-3xl items-center justify-between gap-2 px-2">
          <div className="flex items-center">
            <Sheet>
              <SheetTrigger asChild>
                <Button size="icon" variant="ghost" aria-label="Ouvrir le menu">
                  <MenuIcon className="size-5" />
                </Button>
              </SheetTrigger>
              <SheetContent side="left" className="p-0">
                <SheetHeader className="px-4">
                  <SheetTitle className="flex items-center gap-2">
                    <CrossIcon className="size-5 text-primary-text" />
                    <span>PharmaPocket</span>
                  </SheetTitle>
                </SheetHeader>
                <Separator />
                <ScrollArea className="h-[calc(100dvh-4rem)] px-2">
                  <div className="space-y-1 p-2">
                    {menuLinks.map((item) => (
                      <SheetClose key={item.href} asChild>
                        <Link
                          href={item.href}
                          className={cn(
                            "flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent",
                            isActivePath(pathname, item) ? "bg-accent" : ""
                          )}
                        >
                          <item.Icon className="size-4" />
                          <span className="truncate">{item.label}</span>
                          {item.href === REVIEW_HREF && dueCount > 0 ? (
                            <span className="ml-auto rounded-full bg-primary px-2 py-0.5 text-[10px] font-semibold leading-4 text-primary-foreground">
                              {formatDueCount(dueCount)}
                            </span>
                          ) : null}
                        </Link>
                      </SheetClose>
                    ))}
                    {currentUserIsStaff ? (
                      <>
                        <Separator className="my-2" />
                        <SheetClose asChild>
                          <Link
                            href="/admin"
                            className={cn(
                              "flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent",
                              pathname === "/admin" || pathname.startsWith("/admin/")
                                ? "bg-accent"
                                : ""
                            )}
                          >
                            <SettingsIcon className="size-4" />
                            <span className="truncate">Admin</span>
                          </Link>
                        </SheetClose>
                      </>
                    ) : null}
                  </div>

                  <Separator className="my-2" />

                  <div className="space-y-1 p-2">
                    <div className="px-3 py-2 text-xs font-semibold text-muted-foreground">
                      Thèmes
                    </div>

                    <div className="flex flex-wrap gap-2 px-2 pb-2">
                      {(["pharmacologie", "maladies", "classes"] as Taxonomy[]).map((t) => (
                        <SheetClose key={t} asChild>
                          <Button
                            type="button"
                            size="sm"
                            variant={taxonomy === t ? "default" : "outline"}
                            onClick={() => goToTaxonomy(t)}
                          >
                            {t}
                          </Button>
                        </SheetClose>
                      ))}
                    </div>

                    <div className="px-2">
                      {loadingTree ? (
                        <div className="px-2 py-2 text-sm text-muted-foreground">Chargement…</div>
                      ) : null}
                      {!loadingTree && tree?.tree?.length ? (
                        <TaxonomyTreeNav nodes={tree.tree} onSelect={goToNode} />
                      ) : null}
                      {!loadingTree && !tree?.tree?.length ? (
                        <div className="px-2 py-2 text-sm text-muted-foreground">Aucune donnée.</div>
                      ) : null}
                    </div>
                  </div>

                  <Separator className="my-2" />

                  <div className="space-y-1 p-2">
                    <div className="px-3 py-2 text-xs font-semibold text-muted-foreground">
                      Compte
                    </div>

                    {currentUserEmail ? (
                      <div className="space-y-1">
                        <div className="px-3 py-1 text-xs text-muted-foreground truncate">
                          {currentUserEmail}
                        </div>

                        {currentUserIsStaff ? (
                          <>
                            <div className="px-3 pt-3 pb-1 text-xs font-semibold text-muted-foreground">
                              Admin
                            </div>

                            <SheetClose asChild>
                              <Link
                                href="/admin/packs"
                                className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                              >
                                <PackageIcon className="size-4" />
                                <span className="truncate">Packs</span>
                              </Link>
                            </SheetClose>

                            <SheetClose asChild>
                              <Link
                                href="/admin/vignettes"
                                className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                              >
                                <ImageIcon className="size-4" />
                                <span className="truncate">Vignettes</span>
                              </Link>
                            </SheetClose>
                          </>
                        ) : null}

                        <SheetClose asChild>
                          <Link
                            href="/account"
                            className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                          >
                            <UserIcon className="size-4" />
                            <span className="truncate">Compte</span>
                          </Link>
                        </SheetClose>

                        <SheetClose asChild>
                          <Link
                            href="/account/preferences"
                            className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                          >
                            <SettingsIcon className="size-4" />
                            <span className="truncate">Préférences</span>
                          </Link>
                        </SheetClose>

                        <SheetClose asChild>
                          <button
                            type="button"
                            className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm hover:bg-accent"
                            onClick={() => {
                              authLogout()
                                .catch(() => {})
                                .finally(() => {
                                  void resetSessionCache(queryClient);
                                  router.push("/discover");
                                });
                            }}
                          >
                            <LogOutIcon className="size-4" />
                            <span className="truncate">Déconnexion</span>
                          </button>
                        </SheetClose>
                      </div>
                    ) : (
                      <div className="space-y-1">
                        <SheetClose asChild>
                          <Link
                            href="/account/login"
                            className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                          >
                            <LogInIcon className="size-4" />
                            <span className="truncate">Connexion</span>
                          </Link>
                        </SheetClose>

                        <SheetClose asChild>
                          <Link
                            href="/account/signup"
                            className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
                          >
                            <UserPlusIcon className="size-4" />
                            <span className="truncate">Inscription</span>
                          </Link>
                        </SheetClose>
                      </div>
                    )}
                  </div>

                  <div className="h-4" />
                </ScrollArea>
              </SheetContent>
            </Sheet>
          </div>

          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <h1 className="px-14 text-center text-sm font-semibold">{title}</h1>
          </div>

          <div className="flex items-center justify-end">{headerRight}</div>
        </div>
      </header>

      <main
        className={cn(
          "mx-auto w-full max-w-3xl px-4 py-4 pb-20 md:pb-8",
          contentClassName
        )}
      >
        {children}
      </main>

      <nav
        aria-label="Navigation principale"
        className="fixed inset-x-0 bottom-0 z-20 border-t bg-background/90 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
      >
        <div className="mx-auto flex h-14 w-full max-w-3xl">
          {tabs.map((tab) => {
            const active = isActivePath(pathname, tab);
            const badge = tab.href === REVIEW_HREF && dueCount > 0 ? dueCount : 0;
            return (
              <Link
                key={tab.href}
                href={tab.href}
                className={cn(
                  "flex min-w-0 flex-1 flex-col items-center justify-center gap-1 px-1 text-xs",
                  active ? "text-primary-text" : "text-muted-foreground"
                )}
                aria-current={active ? "page" : undefined}
                aria-label={badge ? `${tab.label} (${badge} à revoir)` : undefined}
              >
                <span className="relative">
                  <tab.Icon className="size-5 shrink-0" />
                  {badge ? (
                    <span
                      aria-hidden="true"
                      className="absolute -right-2.5 -top-1.5 min-w-4 rounded-full bg-primary px-1 text-center text-[10px] font-semibold leading-4 text-primary-foreground"
                    >
                      {formatDueCount(badge)}
                    </span>
                  ) : null}
                </span>
                <span className="max-w-full truncate">{tab.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
