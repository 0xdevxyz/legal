import type { Metadata } from 'next';
import Verkaufsseite from '@/components/kampagne/Verkaufsseite';

/**
 * Startseite: verkauft direkt (seit 01.12.2026, Preisrunde Variante A).
 * Scan-Eingabe oben, darunter Nachweis, die Tarife Start 29 €, Pro 59 €,
 * Agentur 299 € mit Kaufknopf, Agentur-Abschnitt, Fragen.
 *
 * Verlauf: 02.09. bis 28.09.2026 Early-Access-Seite (Stripe im Testmodus),
 * 28.09. bis 19.10. Verkaufsseite, 19.10. bis 01.12. wieder die Warteliste
 * (am 30.11. null bestätigte Plätze, ein Scan im November). Die alte
 * Produktseite mit allen Tarifen bleibt unter /produkt auf noindex.
 *
 * Was beim Tausch mitgezogen werden muss (test_startseite_indexierung.py
 * haelt es fest):
 * - robots index:true und canonical "/" bleiben HIER. Die Kampagnenseite
 *   /early-access traegt noindex und canonical auf sich selbst; wer sie
 *   unveraendert auf "/" legt, nimmt complyo.de aus dem Index.
 * - Die Kampagnenkennung "startseite" bleibt. /early-access traegt weiter
 *   "ea100-bfsg", sonst misst die Anzeige sich selbst.
 */
export const metadata: Metadata = {
  title: 'Complyo – Website-Compliance prüfen, reparieren, nachweisen',
  description:
    'BFSG, Cookies, Datenschutz und Rechtstexte in einem Scan. Befunde werden im Werkzeug behoben und im Browser nachgemessen. Ab 29 € im Monat, monatlich kündbar.',
  robots: { index: true, follow: true },
  alternates: { canonical: '/' },
  openGraph: {
    title: 'Complyo – Website-Compliance prüfen, reparieren, nachweisen',
    description:
      'Ein Scan für Barrierefreiheit, Cookies, Datenschutz und Rechtstexte. Befunde werden behoben und nachgemessen, mit Prüfprotokoll. Ab 29 € im Monat.',
    url: 'https://complyo.de',
    type: 'website',
  },
};

export default function Page() {
  // Eigene Kennung: organische Besucher der Startseite duerfen sich in der
  // Auswertung nicht mit dem bezahlten Anzeigen-Traffic von /early-access
  // vermischen.
  return <Verkaufsseite kampagne="startseite" />;
}
