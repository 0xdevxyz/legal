'use client';

/**
 * Einrichtung: sechs Schritte vom Anlegen bis zum verlinkten Prüfnachweis.
 *
 * Ersetzt die "Compliance-Journey" (bis 11.12.2026), deren Schritt 1 ein
 * Willkommensvideo verlangte, das es nie gab, und deren Schritte man per Klick
 * abhakte. Hier hakt niemand etwas ab: den Zustand liefert
 * GET /api/einrichtung/stand aus Datenbank und ausgeliefertem HTML der
 * Kundenseite, mit Beleg je Schritt. Die Karte zeigt ihn nur an und bietet
 * für offene Schritte den Weg dorthin.
 */

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight, CheckCircle2, ChevronDown, Circle, Clock, HelpCircle, ListChecks,
  Loader2, MinusCircle, RefreshCw,
} from 'lucide-react';
import apiClient from '@/lib/api';
import { useDashboardStore } from '@/stores/dashboard';

type Zustand = 'erledigt' | 'offen' | 'wartet' | 'unbekannt' | 'entfaellt';

interface Schritt {
  schluessel: string;
  zustand: Zustand;
  beleg: string;
}

interface Stand {
  website: { id: string; url: string; site_id: string } | null;
  schritte: Schritt[];
  erledigt: number;
  gesamt: number;
  html_geprueft_am: string | null;
}

const TITEL: Record<string, string> = {
  website: 'Website anlegen',
  pruefung: 'Erste Prüfung abschließen',
  rechtstexte: 'Impressum und Datenschutzerklärung verlinken',
  banner: 'Cookie-Banner einbinden',
  // Daniel, 11.12.2026: der Prueftakt heisst ueberall woechentlich (test_pruef_takt.py).
  ueberwachung: 'Wöchentliche Überwachung',
  nachweis: 'Prüfnachweis verlinken',
};

const SYMBOL: Record<Zustand, { icon: React.ComponentType<{ className?: string }>; klasse: string; text: string }> = {
  erledigt: { icon: CheckCircle2, klasse: 'text-emerald-600 dark:text-emerald-400', text: 'gemessen erledigt' },
  offen: { icon: Circle, klasse: 'text-[#A85F00] dark:text-[#F59A08]', text: 'offen' },
  wartet: { icon: Clock, klasse: 'text-gray-400 dark:text-zinc-500', text: 'wartet auf den Schritt davor' },
  unbekannt: { icon: HelpCircle, klasse: 'text-gray-400 dark:text-zinc-500', text: 'nicht messbar' },
  entfaellt: { icon: MinusCircle, klasse: 'text-gray-400 dark:text-zinc-500', text: 'noch nicht möglich' },
};

const holeStand = async (websiteId?: string, frisch = false): Promise<Stand> => {
  const { data } = await apiClient.get('/api/einrichtung/stand', {
    params: { ...(websiteId ? { website_id: websiteId } : {}), ...(frisch ? { frisch: true } : {}) },
  });
  return data;
};

export const EinrichtungsKarte: React.FC = () => {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { currentWebsite } = useDashboardStore();
  const websiteId = currentWebsite?.id;
  const [aufgeklappt, setAufgeklappt] = useState(false);
  const [misstNeu, setMisstNeu] = useState(false);

  const { data, isLoading, isError } = useQuery<Stand>({
    queryKey: ['einrichtung', websiteId ?? 'erste'],
    queryFn: () => holeStand(websiteId),
    staleTime: 60_000,
  });

  const neuMessen = async () => {
    setMisstNeu(true);
    try {
      const frisch = await holeStand(websiteId, true);
      queryClient.setQueryData(['einrichtung', websiteId ?? 'erste'], frisch);
    } finally {
      setMisstNeu(false);
    }
  };

  // Lieber nichts zeigen als einen Stand behaupten, der nicht gemessen ist.
  if (isLoading || isError || !data) return null;

  const fertig = data.gesamt > 0 && data.erledigt === data.gesamt;
  const offenSichtbar = !fertig || aufgeklappt;
  const prozent = data.gesamt ? Math.round((data.erledigt / data.gesamt) * 100) : 0;

  const weg = (s: Schritt): { knopf: string; aktion: () => void } | null => {
    if (s.zustand !== 'offen') return null;
    switch (s.schluessel) {
      case 'website':
        return { knopf: 'Website eintragen', aktion: () => document.getElementById('website-url-input')?.focus() };
      case 'pruefung':
        return { knopf: 'Jetzt prüfen', aktion: () => window.dispatchEvent(new CustomEvent('complyo:rescan')) };
      case 'rechtstexte':
        return { knopf: 'Rechtstexte erstellen', aktion: () => window.dispatchEvent(new CustomEvent('complyo:open-wizard')) };
      case 'banner':
        return { knopf: 'Einbaucode holen', aktion: () => router.push('/cookie-compliance') };
      case 'nachweis':
        return { knopf: 'Link holen', aktion: () => router.push('/accessibility/statement') };
      default:
        return null;
    }
  };

  return (
    <section
      aria-label="Einrichtung"
      className="rounded-2xl border bg-white dark:bg-zinc-900/60 border-gray-200 dark:border-zinc-800 overflow-hidden"
    >
      <div className="px-5 py-4">
        <div className="flex flex-wrap items-center gap-3">
          <ListChecks className="w-4 h-4 shrink-0" style={{ color: 'var(--lime)' }} aria-hidden />
          <h2 className="text-sm font-semibold text-gray-900 dark:text-white">
            Einrichtung{data.website ? ` von ${data.website.url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}` : ''}
          </h2>
          <span className="text-sm text-gray-600 dark:text-zinc-400">
            {data.erledigt} von {data.gesamt} Schritten gemessen erledigt
          </span>
          <div className="ml-auto flex items-center gap-2">
            <button
              onClick={neuMessen}
              disabled={misstNeu}
              className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-gray-700 dark:text-zinc-300 border border-gray-300 dark:border-zinc-700 hover:bg-gray-50 dark:hover:bg-zinc-800 disabled:opacity-60"
            >
              {misstNeu ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              Neu messen
            </button>
            {fertig && (
              <button
                onClick={() => setAufgeklappt(!aufgeklappt)}
                aria-expanded={aufgeklappt}
                aria-label={aufgeklappt ? 'Schritte zuklappen' : 'Schritte anzeigen'}
                className="rounded-lg p-1.5 text-gray-600 dark:text-zinc-400 hover:bg-gray-50 dark:hover:bg-zinc-800"
              >
                <ChevronDown className={`w-4 h-4 transition-transform ${aufgeklappt ? 'rotate-180' : ''}`} />
              </button>
            )}
          </div>
        </div>

        <div
          className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-zinc-800"
          role="progressbar"
          aria-valuenow={prozent}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Fortschritt der Einrichtung"
        >
          <div className="h-full rounded-full bg-[#F59A08] transition-all duration-500" style={{ width: `${prozent}%` }} />
        </div>

        {offenSichtbar && (
          <ol className="mt-4 space-y-3">
            {data.schritte.map((s) => {
              const sym = SYMBOL[s.zustand] ?? SYMBOL.unbekannt;
              const Icon = sym.icon;
              const w = weg(s);
              return (
                <li key={s.schluessel} className="flex flex-wrap items-start gap-3">
                  <Icon className={`mt-0.5 w-5 h-5 shrink-0 ${sym.klasse}`} aria-hidden />
                  <div className="flex-1 min-w-[12rem]">
                    <p className={`text-sm font-semibold ${s.zustand === 'erledigt' || s.zustand === 'offen' ? 'text-gray-900 dark:text-white' : 'text-gray-600 dark:text-zinc-400'}`}>
                      {TITEL[s.schluessel] ?? s.schluessel}
                      <span className="sr-only">: {sym.text}</span>
                    </p>
                    {s.beleg && (
                      <p className="mt-0.5 text-sm leading-relaxed text-gray-600 dark:text-zinc-400">{s.beleg}</p>
                    )}
                  </div>
                  {w && (
                    <button
                      onClick={w.aktion}
                      className="ml-8 sm:ml-0 shrink-0 flex items-center gap-1.5 rounded-xl bg-[#F59A08] px-3.5 py-2 text-sm font-bold text-zinc-950 hover:bg-[#FBAE05]"
                    >
                      {w.knopf}
                      <ArrowRight className="w-4 h-4" />
                    </button>
                  )}
                </li>
              );
            })}
          </ol>
        )}

        {offenSichtbar && (
          <p className="mt-4 text-xs text-gray-500 dark:text-zinc-500 leading-relaxed">
            Jeder Haken beruht auf einer Messung in complyo oder im Quelltext Ihrer Startseite.
            Von Hand abhaken lässt sich nichts.
          </p>
        )}
      </div>
    </section>
  );
};

export default EinrichtungsKarte;
