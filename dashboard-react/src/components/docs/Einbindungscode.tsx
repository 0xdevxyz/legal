'use client';

import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';
import { useActiveSite } from '@/contexts/ActiveSiteContext';
import { generateSiteId } from '@/lib/siteIdUtils';

const API_BASE = 'https://api.complyo.de';
const PLATZHALTER = 'IHRE-SITE-ID';

/** Derselbe Einbaucode wie auf der Banner-Seite (IntegrationGuide): erst der
 *  Blocker, dann das Banner. Ohne Blocker laufen Tracker vor der Einwilligung. */
export function einbaucode(siteId: string): string {
  return `<!-- complyo: zuerst der Blocker, dann das Banner -->
<script src="${API_BASE}/public/cookie-blocker.js" data-site-id="${siteId}"></script>
<script src="${API_BASE}/api/widgets/cookie-compliance.js" data-site-id="${siteId}" data-complyo-site-id="${siteId}" async></script>`;
}

/**
 * Codeblock mit Kopierknopf. Traegt die Kennung der gewaehlten Website ein,
 * sobald das Konto eine hat; vorher steht der Platzhalter da und der Hinweis,
 * woher die Kennung kommt. Der Code bricht um statt rechts abgeschnitten zu
 * werden (12.12.2026: Schnipsel endete mitten in data-site-id).
 */
export default function Einbindungscode({ code }: { code?: string }) {
  const { activeSite } = useActiveSite();
  const [kopiert, setKopiert] = useState(false);
  const siteId = activeSite ? generateSiteId(activeSite.url) : PLATZHALTER;
  const text = code ?? einbaucode(siteId);

  const kopieren = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setKopiert(true);
      setTimeout(() => setKopiert(false), 2000);
    } catch {
      /* Zwischenablage gesperrt: der Code laesst sich weiter markieren */
    }
  };

  return (
    <div className="my-3">
      <div className="relative">
        <pre className="dark:bg-zinc-800 bg-gray-100 rounded-lg p-4 pr-28 text-sm dark:text-green-400 text-gray-800 whitespace-pre-wrap break-all">
          <code>{text}</code>
        </pre>
        <button
          type="button"
          onClick={kopieren}
          aria-label="Code kopieren"
          className="absolute top-2 right-2 inline-flex items-center gap-1 rounded-md border dark:border-zinc-600 border-gray-300 dark:bg-zinc-900 bg-white px-2 py-1 text-xs dark:text-zinc-200 text-gray-700 hover:bg-gray-50 dark:hover:bg-zinc-700"
        >
          {kopiert ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
          {kopiert ? 'Kopiert' : 'Kopieren'}
        </button>
      </div>
      {!code && (
        <p className="text-xs dark:text-zinc-500 text-gray-500 mt-1">
          {activeSite
            ? <>Die Kennung Ihrer Website {activeSite.url.replace(/^https?:\/\//, '')} ist bereits eingetragen.</>
            : <>Ersetzen Sie {PLATZHALTER} durch die Kennung Ihrer Website. Sie steht hier fertig eingetragen, sobald Sie Ihre Website auf dem Dashboard geprüft haben.</>}
        </p>
      )}
    </div>
  );
}
