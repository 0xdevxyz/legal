// Anzeigenamen der Tarife. Gemeinsam fuer die Aboseite und die Kaufbestaetigung
// auf dem Dashboard (?kauf=<tarif>): dort wird nur ein Schluessel aus dieser
// Liste angezeigt, nie freier Text aus der Adresszeile.
export const TARIF_NAMEN: Record<string, string> = {
  free: 'Kostenlos', single: 'Einzelne Säule', pro: 'Pro-Paket',
  agency: 'Agentur', expert: 'Expertenservice', update: 'Updateservice', monitor: 'Monitoring',
  unknown: 'Unbekannt',
};

/** Name eines bezahlten Tarifs fuer die Kaufbestaetigung, sonst null. */
export function bezahlterTarifName(schluessel: string | null | undefined): string | null {
  if (!schluessel || schluessel === 'free' || schluessel === 'unknown') return null;
  return TARIF_NAMEN[schluessel] ?? null;
}
