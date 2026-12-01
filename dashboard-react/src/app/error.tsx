'use client'

import { AlertTriangle, RotateCcw, Home } from 'lucide-react';

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  return (
    <main className="px-4 sm:px-6 py-6 flex items-center justify-center px-4">
      <div className="max-w-md w-full text-center">
        <div className="mb-6 flex justify-center">
          <div className="w-16 h-16 bg-red-500/20 rounded-full flex items-center justify-center">
            <AlertTriangle className="w-8 h-8 text-red-400" />
          </div>
        </div>
        <h1 className="text-2xl font-bold mb-3">Etwas ist schiefgelaufen</h1>
        <p className="dark:text-gray-400 text-gray-600 mb-8">
          Ein unerwarteter Fehler ist aufgetreten. Bitte versuchen Sie es erneut oder kehren Sie zur Startseite zurueck.
        </p>
        <div className="flex flex-col sm:flex-row gap-3 justify-center">
          <button
            onClick={() => reset()}
            className="text-white inline-flex items-center justify-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition-colors"
          >
            <RotateCcw className="w-4 h-4" />
            Erneut versuchen
          </button>
          {/* Bewusst kein <Link>: nach einem Fehler soll die Seite komplett neu laden. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a
            href="/"
            className="inline-flex items-center justify-center gap-2 px-6 py-3 dark:bg-zinc-800 bg-gray-100 hover:bg-gray-600 rounded-lg font-medium transition-colors"
          >
            <Home className="w-4 h-4" />
            Zur Startseite
          </a>
        </div>
        <p className="mt-8 text-xs text-gray-600">
          Fehler-ID: {error?.digest || 'unbekannt'}
        </p>
      </div>
    </main>
  )
}
