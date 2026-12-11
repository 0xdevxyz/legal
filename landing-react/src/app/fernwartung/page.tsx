import type { Metadata } from 'next';
import Link from 'next/link';
import { ANBIETER } from '@/lib/anbieter';

/**
 * Downloadseite des Fernwartungsprogramms (Klon von https://loqal.io/fernwartung/).
 *
 * Das Programm heißt "loqal Fernwartung" (eigener Build von RustDesk 1.5.4, AGPL-3.0),
 * Anbieter ist derselbe wie bei complyo. Die Dateien liegen an EINER Stelle, auf
 * loqal.io unter /fernwartung/dl/. Ein neuer Build wird dort getauscht; hier sind
 * dann nur Dateinamen und Größen in DATEIEN nachzuziehen.
 *
 * noindex: Werkzeug für begleitete Hilfe, kein Suchziel.
 */
const DL = 'https://loqal.io/fernwartung/dl/';
const VERSION = '1.5.4';
const DATEIEN = {
  windows: DL + 'loqal-Fernwartung-' + VERSION + '-windows.exe',
  windowsMsi: DL + 'loqal-Fernwartung-' + VERSION + '-windows.msi',
  mac: DL + 'loqal-Fernwartung-' + VERSION + '-mac-arm64.dmg',
  quellcode: DL + 'loqal-Fernwartung-' + VERSION + '-quellcode.tar.gz',
  pruefsummen: DL + 'SHA256SUMS.txt',
};

export const metadata: Metadata = {
  title: 'Fernwartung laden | Complyo',
  description:
    'Das Fernwartungsprogramm für Windows und Mac: laden, öffnen, Kennung nennen.',
  robots: { index: false, follow: false },
  alternates: { canonical: '/fernwartung/' },
};

const SCHRITTE: { titel: string; text: string }[] = [
  {
    titel: 'Laden und öffnen.',
    text: 'Unter Windows starten Sie die geladene Datei per Doppelklick. Am Mac öffnen Sie die Datei und ziehen das Programm in den Ordner Programme.',
  },
  {
    titel: 'Sicherheitsabfrage bestätigen.',
    text: 'Windows zeigt beim ersten Start einen blauen Hinweis: Klicken Sie auf „Weitere Informationen“ und dann auf „Trotzdem ausführen“. Am Mac öffnen Sie nach dem ersten Startversuch die Systemeinstellungen, gehen zu „Datenschutz & Sicherheit“ und klicken dort auf „Dennoch öffnen“.',
  },
  {
    titel: 'Kennung nennen.',
    text: 'Das Programm zeigt eine Kennung (ID) und ein Einmalpasswort. Beides nennen Sie uns am Telefon.',
  },
];

export default function FernwartungPage() {
  const telefonLink = 'tel:' + ANBIETER.telefon.replace(/[^+\d]/g, '');

  return (
    <main id="inhalt" tabIndex={-1} className="min-h-screen bg-white">
      <div className="container mx-auto px-4 pt-28 pb-16 max-w-3xl">
        <h1 className="text-4xl font-bold text-gray-900 mb-4">Fernwartung</h1>
        <p className="text-lg text-gray-600 leading-relaxed mb-8 max-w-2xl">
          Mit diesem Programm können wir auf Ihren Wunsch Ihren Bildschirm sehen und Ihnen
          direkt am Rechner helfen. Sie sehen dabei alles mit und können die Sitzung
          jederzeit beenden.
        </p>

        <div className="grid gap-4 sm:grid-cols-2 mb-4">
          <a
            href={DATEIEN.windows}
            className="group block rounded-xl border border-gray-200 bg-white p-6 transition-colors hover:border-gray-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gray-900"
          >
            <span className="block text-xl font-semibold text-gray-900 mb-1">Windows</span>
            <span className="block text-sm text-gray-600">
              Windows 10 und 11, 64 Bit. Startet ohne Installation. 26 MB
            </span>
            <span className="mt-4 inline-block rounded-full bg-gray-900 px-5 py-2.5 text-sm font-semibold text-white">
              Für Windows laden
            </span>
          </a>
          <a
            href={DATEIEN.mac}
            className="group block rounded-xl border border-gray-200 bg-white p-6 transition-colors hover:border-gray-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gray-900"
          >
            <span className="block text-xl font-semibold text-gray-900 mb-1">Mac</span>
            <span className="block text-sm text-gray-600">
              Macs mit Apple-Chip (M1 oder neuer). 31 MB
            </span>
            <span className="mt-4 inline-block rounded-full bg-gray-900 px-5 py-2.5 text-sm font-semibold text-white">
              Für Mac laden
            </span>
          </a>
        </div>
        <p className="text-sm text-gray-600 mb-12">
          Soll das Programm dauerhaft auf einem Windows-Rechner bleiben, gibt es auch ein{' '}
          <a href={DATEIEN.windowsMsi} className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
            Installationspaket (msi, 27 MB)
          </a>
          .
        </p>

        <h2 className="text-2xl font-bold text-gray-900 mb-5">So geht es</h2>
        <ol className="space-y-5 mb-12">
          {SCHRITTE.map((s, i) => (
            <li key={s.titel} className="flex gap-4 text-gray-700 leading-relaxed">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-gray-300 text-sm font-semibold text-gray-900"
              >
                {i + 1}
              </span>
              <span>
                <strong className="font-semibold text-gray-900">{s.titel}</strong> {s.text}
              </span>
            </li>
          ))}
        </ol>

        <div className="rounded-xl border border-gray-200 bg-white p-6 space-y-3 text-gray-700 leading-relaxed mb-12">
          <p>
            <strong className="font-semibold text-gray-900">Gut zu wissen:</strong> Ein Zugriff
            ist nur möglich, wenn Sie uns Kennung und Passwort nennen oder die Anfrage am
            Bildschirm annehmen. Die Verbindung läuft über unseren eigenen Server.
          </p>
          <p>Nach der Sitzung können Sie das Programm einfach schließen oder wieder löschen.</p>
          <p>
            Bei Fragen können Sie uns gern anrufen:{' '}
            <a href={telefonLink} className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
              {ANBIETER.telefon}
            </a>
            .
          </p>
        </div>

        <div className="border-t border-gray-200 pt-6 text-sm text-gray-600 leading-relaxed space-y-2">
          <p>
            Das Programm heißt „loqal Fernwartung“ ({VERSION}) und kommt wie Complyo von{' '}
            {ANBIETER.name}. Es beruht auf der freien Software RustDesk und steht wie diese
            unter der GNU Affero General Public License, Version 3. Den{' '}
            <a href={DATEIEN.quellcode} className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
              Quellcode unserer Anpassung
            </a>{' '}
            und die{' '}
            <a href={DATEIEN.pruefsummen} className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
              Prüfsummen der Dateien
            </a>{' '}
            finden Sie hier. Die Dateien werden von loqal.io geladen.
          </p>
          <p>
            <Link href="/impressum/" className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
              Impressum
            </Link>{' '}
            ·{' '}
            <Link href="/datenschutz/" className="text-akzent-700 underline underline-offset-2 hover:text-akzent-800">
              Datenschutz
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}
