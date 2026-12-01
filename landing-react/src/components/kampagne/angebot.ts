/**
 * Die Tarife der Startseite und der Preistabelle, an einer Stelle.
 *
 * Preisrunde 01.12.2026 (Daniel, Variante A): Einstieg 29 € (eine Säule),
 * Pro 59 € statt 89 €, Agentur 299 € statt 599 €. Early Access entfällt: der
 * Gutschein (40 € auf zwölf Monate) bleibt im Stripe-Konto, das Backend
 * vergibt ihn aber nicht mehr (EARLY_ACCESS_PLAETZE=0).
 *
 * Preistabelle, Startseite, Agentur-Abschnitt, Ergebnisseite und Rechner
 * lesen diese Werte. Zwei Kopien wären die nächste "49 gezeigt, 89
 * gebucht"-Falle. Gebucht wird über GET /api/stripe/plans und die
 * Stripe-Preise in der .env; tests/test_angebot_preise.py hält beide Seiten
 * zusammen.
 */
export const PREIS_START = '29 €';
export const PREIS_PRO = '59 €';
export const PREIS_PRO_JAHR = '590 €';

/** Agentur-Tarif: 25 Kundenwebsites mit vollem Pro-Umfang. */
export const AGENTUR_PREIS_MONAT = '299 €';
export const AGENTUR_PREIS_JAHR = '2.990 €';
export const AGENTUR_PROJEKTE = 25;
