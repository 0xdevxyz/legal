import type { Metadata } from 'next';
import Verkaufsseite from '@/components/kampagne/Verkaufsseite';

/**
 * Anzeigenziel. Bis zum 01.12.2026 die Early-Access-Warteliste (49 € statt
 * 89 € für die ersten 100). Seit der Preisrunde Variante A gibt es keinen
 * Early-Access-Preis mehr; Links aus alten Anzeigen landen auf derselben
 * Verkaufsseite wie "/", mit eigener Kennung, damit die Anzeigen messbar
 * bleiben.
 */
export const metadata: Metadata = {
  title: 'Complyo: Website prüfen, Befunde beheben, ab 29 € im Monat',
  description:
    'BFSG, Cookies, Datenschutz und Rechtstexte in einem Scan. Befunde werden behoben und nachgemessen. Ab 29 € im Monat, monatlich kündbar.',
  // Kein Index: "/" traegt denselben Inhalt und ist die eine indexierbare Seite.
  robots: { index: false, follow: true },
  alternates: { canonical: '/early-access/' },
  openGraph: {
    title: 'Complyo: Website prüfen, Befunde beheben, ab 29 € im Monat',
    description:
      'Website auf BFSG, Cookies, Datenschutz und Rechtstexte prüfen, Befunde beheben, Ergebnis nachmessen.',
    url: 'https://complyo.de/early-access',
    type: 'website',
  },
};

export default function Page() {
  // Eigene Kennung gegenueber der Startseite: nur so laesst sich hinterher
  // sagen, was die bezahlten Anzeigen gebracht haben.
  return <Verkaufsseite kampagne="ea100-bfsg" />;
}
