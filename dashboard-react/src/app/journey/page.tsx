import { redirect } from 'next/navigation';

// Hier lag bis 11.12.2026 die "Compliance-Journey": fuenf Phasen mit 13
// Schritten aus einer Vorlage, die an nichts Gemessenes gebunden war. Schritt 1
// verlangte 80 % eines Willkommensvideos, das es nie gab, der Knopf "Schritt
// abschliessen" scheiterte daher immer. Weitere Schritte versprachen einen
// Fragebogen, ein "offizielles Compliance-Zertifikat" und zum Schluss "Ihre
// Website ist jetzt rundum compliant". Alte Links landen auf dem Dashboard.
export default function JourneyPage() {
  redirect('/');
}
