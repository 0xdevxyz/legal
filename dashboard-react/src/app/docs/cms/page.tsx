import type { Metadata } from 'next';
import Link from 'next/link';
import Einbindungscode from '@/components/docs/Einbindungscode';

export const metadata: Metadata = {
  title: 'Einbindung | Complyo',
};

export default function CmsIntegrationPage() {
  const phpSnippet = `wp_enqueue_script('complyo', 'https://api.complyo.de/api/widgets/cookie-compliance.js', [], null, true);`;

  return (
    <div className="px-4 sm:px-6 py-6">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        {/* Header */}
        <div className="mb-12">
          <h1 className="text-4xl font-bold dark:text-white text-gray-900 mb-4">Einbindung</h1>
          <p className="dark:text-zinc-400 text-gray-600 text-lg">
            Binden Sie das complyo Cookie-Banner in Ihre Website ein: als Code in einer HTML-Seite oder über Ihr CMS.
          </p>
        </div>

        <div className="space-y-10">
          {/* HTML-Seite ohne CMS */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">HTML-Seite (ohne CMS)</h2>
            <ol className="list-decimal pl-5 space-y-1 dark:text-zinc-400 text-gray-600 mb-1">
              <li>Kopieren Sie den Code unten.</li>
              <li>
                Fügen Sie ihn in jeder Seite direkt nach dem öffnenden{' '}
                <code className="dark:text-green-400 text-gray-800 dark:bg-zinc-800 bg-gray-100 px-1 rounded">&lt;head&gt;</code> ein,
                vor allen anderen Skripten. Nur so kann der Blocker Tracker anhalten, bis eine Einwilligung vorliegt.
              </li>
              <li>Laden Sie die Dateien auf Ihren Server und öffnen Sie die Seite in einem privaten Fenster: das Banner erscheint.</li>
            </ol>
            <Einbindungscode />
            <p className="dark:text-zinc-400 text-gray-600 text-sm">
              Nutzen Sie eine gemeinsame Kopfdatei (Include, Template), genügt der Einbau an dieser einen Stelle.
            </p>
          </section>

          {/* WordPress */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">WordPress</h2>
            <p className="dark:text-zinc-400 text-gray-600 mb-3">
              <strong className="dark:text-white text-gray-900">Empfohlen: das Complyo-Plugin.</strong>{' '}
              <a href="https://api.complyo.de/api/cookie-compliance/plugin/wordpress" className="text-green-400 underline">complyo-compliance.zip herunterladen</a>,
              im WordPress-Backend unter Plugins, Installieren, Plugin hochladen einspielen und aktivieren.
              Das Plugin bindet Cookie-Blocker, Banner und Barrierefreiheits-Widget in der richtigen Reihenfolge ein
              und leitet die Site-ID aus Ihrer Domain ab (prüfbar unter Einstellungen, Complyo).
            </p>
            <p className="dark:text-zinc-400 text-gray-600 mb-1">
              Ohne Plugin: Fügen Sie das Script-Tag direkt im Theme-Editor in den{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">&lt;head&gt;</code> ein.
              Alternativ können Sie die PHP-Funktion in der{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">functions.php</code> Ihres
              Child-Themes nutzen.
            </p>

            <p className="dark:text-zinc-500 text-gray-500 text-sm mt-4 mb-1">HTML (im Theme-Header):</p>
            <Einbindungscode />

            <p className="dark:text-zinc-500 text-gray-500 text-sm mt-4 mb-1">PHP (functions.php):</p>
            <Einbindungscode code={phpSnippet} />
          </section>

          {/* Joomla */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">Joomla</h2>
            <p className="dark:text-zinc-400 text-gray-600 mb-3">
              <strong className="dark:text-white text-gray-900">Empfohlen: das Complyo-System-Plugin.</strong>{' '}
              <a href="https://api.complyo.de/api/cookie-compliance/plugin/joomla" className="text-green-400 underline">plg_system_complyo.zip herunterladen</a>,
              unter System, Installieren, Erweiterungen hochladen, dann unter Plugins das System-Plugin „Complyo"
              aktivieren und die Site-ID eintragen.
            </p>
            <p className="dark:text-zinc-400 text-gray-600 mb-1">
              Ohne Plugin: Fügen Sie das Snippet in der{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">index.php</code> Ihres Templates direkt nach dem öffnenden{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">&lt;head&gt;</code> ein.
            </p>
            <Einbindungscode />
          </section>

          {/* Shopify */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">Shopify</h2>
            <p className="dark:text-zinc-400 text-gray-600 mb-1">
              Navigieren Sie zu <strong className="dark:text-white text-gray-900">Online Store → Themes → Edit Code</strong>{' '}
              und fügen Sie das Snippet kurz vor dem schließenden{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">&lt;/body&gt;</code>-Tag in{' '}
              <code className="text-green-400 dark:bg-zinc-800 bg-gray-100 px-1 rounded">theme.liquid</code> ein.
            </p>
            <Einbindungscode />
          </section>

          {/* Wix */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">Wix</h2>
            <p className="dark:text-zinc-400 text-gray-600 mb-1">
              Öffnen Sie den Wix Editor, gehen Sie zu{' '}
              <strong className="dark:text-white text-gray-900">Settings → Custom Code → Head</strong> und fügen Sie
              das Script-Tag dort ein. Wix lädt es automatisch auf jeder Seite.
            </p>
            <Einbindungscode />
          </section>

          {/* Squarespace */}
          <section className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-2xl p-6">
            <h2 className="text-2xl font-bold dark:text-white text-gray-900 mb-3">Squarespace</h2>
            <p className="dark:text-zinc-400 text-gray-600 mb-1">
              Gehen Sie in Squarespace zu{' '}
              <strong className="dark:text-white text-gray-900">Settings → Advanced → Code Injection → Header</strong>{' '}
              und fügen Sie das Snippet ein. Es wird seitenübergreifend geladen.
            </p>
            <Einbindungscode />
          </section>
        </div>

        <div className="mt-12 pt-6 border-t dark:border-zinc-800 border-gray-200 text-center dark:text-zinc-500 text-gray-500 text-sm">
          <Link href="/" className="text-blue-400 hover:text-blue-300">
            ← Zurück zum Dashboard
          </Link>
        </div>
      </div>
    </div>
  );
}
