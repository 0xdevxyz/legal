import { Search, Home, ArrowLeft } from 'lucide-react';
import Link from 'next/link';

export default function NotFound() {
  return (
    <main className="px-4 sm:px-6 py-6 flex items-center justify-center px-4">
      <div className="max-w-md w-full text-center">
        <div className="mb-6">
          <span className="text-8xl font-bold bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
            404
          </span>
        </div>
        <h1 className="text-2xl font-bold mb-3">Seite nicht gefunden</h1>
        <p className="dark:text-gray-400 text-gray-600 mb-8">
          Die angeforderte Seite existiert nicht oder wurde verschoben.
        </p>
        <div className="flex flex-col sm:flex-row gap-3 justify-center">
          <Link
            href="/"
            className="text-white inline-flex items-center justify-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition-colors"
          >
            <Home className="w-4 h-4" />
            Zum Dashboard
          </Link>
          <a
            href="javascript:history.back()"
            className="inline-flex items-center justify-center gap-2 px-6 py-3 dark:bg-zinc-800 bg-gray-100 hover:bg-gray-600 rounded-lg font-medium transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            Zurueck
          </a>
        </div>
      </div>
    </main>
  )
}
