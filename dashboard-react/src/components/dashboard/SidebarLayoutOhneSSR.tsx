'use client';

// Seit Next 15 ist `next/dynamic` mit `ssr: false` nur noch in Client
// Components erlaubt. Bis Next 14 stand dieser Aufruf direkt im Root-Layout
// (Server Component); das Verhalten bleibt gleich: die Seitenleiste wird erst
// im Browser gerendert.
import dynamic from 'next/dynamic';

export const SidebarLayoutOhneSSR = dynamic(
  () => import('@/components/dashboard/SidebarLayout').then((m) => m.SidebarLayout),
  { ssr: false }
);
