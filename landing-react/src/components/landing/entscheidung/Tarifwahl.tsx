'use client';

import React, { useEffect, useId, useRef, useState } from 'react';
import { ArrowRight, Check, Gauge, Info } from 'lucide-react';
import { complianceApi } from '@/lib/api';
import { useHerkunft, mitHerkunft } from '@/lib/herkunft';
import { PREIS_START, PREIS_PRO, AGENTUR_PREIS_MONAT, AGENTUR_PROJEKTE } from '@/components/kampagne/angebot';

const APP_URL = process.env.NEXT_PUBLIC_APP_URL || 'https://app.complyo.de';

/**
 * Tarifauswahl: welcher Tarif passt, aus Messung und Kernfragen.
 *
 * Anlass (Daniel, 11.12.2026): Nach dem Scan standen vier Tarife da, und der
 * Besucher musste selbst herausfinden, welcher passt. Jetzt beantwortet er
 * während der Messung die Fragen, die keine Messung beantwortet (wie viele
 * Websites, Banner behalten, BFSG-Angaben, was Complyo übernehmen soll), und
 * bekommt mit dem Ergebnis eine begründete Empfehlung samt Knopf in die
 * Registrierung mit vorbelegtem Tarif.
 *
 * Die Regeln stehen im Backend (tarifwahl.py, POST /api/tarifwahl), nicht
 * hier: die BFSG-Einordnung nimmt dort dieselbe Regel wie Pflichtenradar und
 * Scan. Diese Komponente fragt, zeigt an und setzt die Preise aus angebot.ts
 * dazu. Das Backend nennt keine Beträge.
 *
 * Die Antworten liegen im Aufrufer (WebsiteScanner), weil die Komponente
 * während des Scans an anderer Stelle steht als danach; sonst wären sie beim
 * Eintreffen des Ergebnisses weg.
 *
 * Was hier nicht hingehört (Haftungslinie): "Sie brauchen", "damit sind Sie
 * abgesichert", Zustandsbehauptungen. Die Empfehlung nennt, was gemessen und
 * was angegeben wurde, und muss auch Free oder Start ergeben können.
 */
export type TarifAntworten = {
  websites?: 'eine' | 'mehrere' | 'viele' | 'kunden';
  banner?: 'behalten' | 'wechseln' | 'keiner';
  verbraucher_vertrag?: boolean;
  beschaeftigte?: string;
  umsatz?: string;
  wuensche: string[];
};

export const LEERE_ANTWORTEN: TarifAntworten = { wuensche: [] };

type Messung = {
  bereiche: { cookies: number; barrierefreiheit: number; dsgvo: number; rechtstexte: number };
  banner_anbieter: string | null;
};

type Empfehlung = {
  tarif: 'free' | 'single' | 'pro' | 'agency';
  tarif_name: string;
  module: string[];
  bausteine: { id: string; name: string; grund: string }[];
  gruende: string[];
  hinweise: string[];
  bfsg: { status: string; label: string; text: string };
  register_pfad: string;
  grundlage: string;
};

export function messungAusScan(scanResult: any): Messung | null {
  if (!scanResult?.pillars) return null;
  const n = (k: string) => Number(scanResult.pillars?.[k]?.issues ?? 0) || 0;
  return {
    bereiche: {
      cookies: n('cookies'),
      barrierefreiheit: n('accessibility'),
      dsgvo: n('gdpr'),
      rechtstexte: n('legal'),
    },
    banner_anbieter: scanResult.bannerAnbieter ?? null,
  };
}

const befunde = (n: number) => (n === 1 ? '1 Befund' : `${n} Befunde`);
const zahl = (preis: string) => parseInt(preis.replace(/\D/g, ''), 10);

const PREIS: Record<Empfehlung['tarif'], string> = {
  free: '0 €',
  single: `${PREIS_START} im Monat`,
  pro: `${PREIS_PRO} im Monat`,
  agency: `${AGENTUR_PREIS_MONAT} im Monat`,
};

const KNOPF: Record<Empfehlung['tarif'], string> = {
  free: 'Kostenlos registrieren',
  single: 'Mit Start beginnen',
  pro: 'Pro buchen',
  agency: 'Agentur buchen',
};

function Auswahl<T extends string>({
  name, wert, optionen, onChange,
}: {
  name: string;
  wert: T | undefined;
  optionen: { wert: T; text: string }[];
  onChange: (w: T) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {optionen.map((o) => (
        <label
          key={o.wert}
          className={`cursor-pointer rounded-xl border-2 px-4 py-2.5 text-sm font-medium transition-colors focus-within:ring-4 focus-within:ring-akzent-100 ${
            wert === o.wert
              ? 'border-gray-900 bg-gray-900 text-white'
              : 'border-gray-200 bg-white text-gray-800 hover:border-gray-400'
          }`}
        >
          <input
            type="radio"
            name={name}
            value={o.wert}
            checked={wert === o.wert}
            onChange={() => onChange(o.wert)}
            className="sr-only"
          />
          {o.text}
        </label>
      ))}
    </div>
  );
}

export default function Tarifwahl({
  antworten, setAntworten, scanResult, laeuft,
}: {
  antworten: TarifAntworten;
  setAntworten: (a: TarifAntworten) => void;
  scanResult: any | null;
  laeuft: boolean;
}) {
  const id = useId();
  const gemessen = useHerkunft();
  const messung = messungAusScan(scanResult);
  const [empfehlung, setEmpfehlung] = useState<Empfehlung | null>(null);
  const [fehler, setFehler] = useState(false);
  const lauf = useRef(0);

  const setze = (teil: Partial<TarifAntworten>) => setAntworten({ ...antworten, ...teil });
  const wunsch = (w: string) =>
    setze({
      wuensche: antworten.wuensche.includes(w)
        ? antworten.wuensche.filter((x) => x !== w)
        : [...antworten.wuensche, w],
    });

  const bereit = Boolean(messung && antworten.websites && antworten.banner);
  const schluessel = JSON.stringify([antworten, messung]);

  useEffect(() => {
    if (!bereit) {
      setEmpfehlung(null);
      return;
    }
    const meiner = ++lauf.current;
    // Kurz warten: wer drei Kästchen hintereinander anklickt, löst einen
    // Abruf aus und nicht drei.
    const t = setTimeout(async () => {
      try {
        const e = await complianceApi.tarifwahl(antworten, messung);
        if (meiner === lauf.current) {
          setEmpfehlung(e);
          setFehler(false);
        }
      } catch {
        if (meiner === lauf.current) setFehler(true);
      }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schluessel, bereit]);

  const b = messung?.bereiche;
  const anbieter = messung?.banner_anbieter;

  const ziel = (pfad: string, tarif: string) => {
    const herkunft = new URLSearchParams(gemessen);
    // Kennung der Auswahlhilfe, damit sich ein Kauf ihr zuordnen lässt.
    if (!herkunft.get('utm_term')) herkunft.set('utm_term', `tarifwahl-${tarif}`);
    return mitHerkunft(`${APP_URL}${pfad}`, herkunft);
  };

  const zweiEinzeln = `${zahl(PREIS_START) * 2} €`;

  return (
    <section
      aria-labelledby={`${id}-titel`}
      className="bg-white rounded-2xl border-2 border-gray-200 p-6 sm:p-8 text-left"
    >
      <div className="inline-flex items-center gap-2 bg-akzent-100 rounded-full px-3 py-1 mb-3">
        <Gauge className="w-4 h-4 text-akzent-700" aria-hidden="true" />
        <span className="text-xs font-semibold text-akzent-800 uppercase tracking-wide">Tarifauswahl</span>
      </div>
      <h3 id={`${id}-titel`} className="font-heading text-2xl font-extrabold text-gray-900 mb-2">
        Welcher Tarif passt zu Ihnen?
      </h3>
      <p className="text-gray-600 leading-relaxed mb-6" role="status">
        {laeuft
          ? 'Die Messung Ihrer Website läuft. Vier Fragen kann keine Messung beantworten, die stellen wir in der Zwischenzeit.'
          : 'Die Messung liegt vor. Zusammen mit Ihren Angaben ergibt sich daraus eine Empfehlung mit Begründung.'}
      </p>

      <div className="space-y-7">
        <fieldset>
          <legend className="font-semibold text-gray-900 mb-2.5">1. Um wie viele Websites geht es?</legend>
          <Auswahl
            name={`${id}-websites`}
            wert={antworten.websites}
            onChange={(w) => setze({ websites: w })}
            optionen={[
              { wert: 'eine', text: 'Eine Website' },
              { wert: 'mehrere', text: '2 bis 5 eigene' },
              { wert: 'viele', text: '6 oder mehr eigene' },
              { wert: 'kunden', text: 'Ich betreue Websites für Kunden' },
            ]}
          />
        </fieldset>

        <fieldset>
          <legend className="font-semibold text-gray-900 mb-1">
            2. Nutzen Sie bereits einen Cookie-Banner, etwa Cookiebot, Usercentrics oder Borlabs?
          </legend>
          <p className="text-sm text-gray-600 mb-2.5">
            {!messung
              ? 'Die Messung prüft gerade, ob ein bekannter Banner eingebunden ist.'
              : anbieter
                ? `Gemessen: Auf Ihrer Website ist ${anbieter} eingebunden.`
                : 'Gemessen: Im Quelltext der Startseite steht keiner der bekannten Banner. Einen Banner, der erst nachgeladen wird, sieht die Messung nicht immer.'}
            {b && b.cookies > 0 ? ` Im Bereich Cookies: ${befunde(b.cookies)}.` : ''}
          </p>
          <Auswahl
            name={`${id}-banner`}
            wert={antworten.banner}
            onChange={(w) => setze({ banner: w })}
            optionen={[
              { wert: 'behalten', text: 'Ja, und ich behalte ihn' },
              { wert: 'wechseln', text: 'Ja, ich möchte ihn ersetzen' },
              { wert: 'keiner', text: 'Nein' },
            ]}
          />
        </fieldset>

        <fieldset>
          <legend className="font-semibold text-gray-900 mb-1">3. Kommt das BFSG für Sie in Frage?</legend>
          <p className="text-sm text-gray-600 mb-3">
            Das Barrierefreiheitsstärkungsgesetz hängt an drei Angaben, die auf keiner Website stehen.
            {b && b.barrierefreiheit > 0 ? ` Gemessen zur Barrierefreiheit: ${befunde(b.barrierefreiheit)}.` : ''}
          </p>
          <div className="space-y-4">
            <div>
              <p id={`${id}-vertrag`} className="text-sm font-medium text-gray-800 mb-2">
                Können Verbraucher über die Website etwas kaufen, buchen oder einen Vertrag schließen?
              </p>
              <div role="group" aria-labelledby={`${id}-vertrag`}>
                <Auswahl
                  name={`${id}-vertrag-wahl`}
                  wert={antworten.verbraucher_vertrag === undefined ? undefined : antworten.verbraucher_vertrag ? 'ja' : 'nein'}
                  onChange={(w) => setze({ verbraucher_vertrag: w === 'ja' })}
                  optionen={[
                    { wert: 'ja', text: 'Ja' },
                    { wert: 'nein', text: 'Nein, die Website informiert nur' },
                  ]}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="block text-sm font-medium text-gray-800">
                Beschäftigte
                <select
                  value={antworten.beschaeftigte ?? ''}
                  onChange={(e) => setze({ beschaeftigte: e.target.value || undefined })}
                  className="mt-1.5 block w-full rounded-xl border-2 border-gray-200 bg-white px-3 py-2.5 text-gray-900 focus:border-akzent-600 focus:ring-4 focus:ring-akzent-100 outline-none"
                >
                  <option value="">Bitte wählen</option>
                  <option value="1-9">1 bis 9</option>
                  <option value="10-49">10 bis 49</option>
                  <option value="50-249">50 bis 249</option>
                  <option value="250+">250 oder mehr</option>
                </select>
              </label>
              <label className="block text-sm font-medium text-gray-800">
                Jahresumsatz
                <select
                  value={antworten.umsatz ?? ''}
                  onChange={(e) => setze({ umsatz: e.target.value || undefined })}
                  className="mt-1.5 block w-full rounded-xl border-2 border-gray-200 bg-white px-3 py-2.5 text-gray-900 focus:border-akzent-600 focus:ring-4 focus:ring-akzent-100 outline-none"
                >
                  <option value="">Bitte wählen</option>
                  <option value="<=2m">bis 2 Mio. €</option>
                  <option value="2-10m">2 bis 10 Mio. €</option>
                  <option value="10-50m">10 bis 50 Mio. €</option>
                  <option value=">50m">über 50 Mio. €</option>
                </select>
              </label>
            </div>
          </div>
        </fieldset>

        <fieldset>
          <legend className="font-semibold text-gray-900 mb-1">4. Was soll Complyo für Sie übernehmen?</legend>
          <p className="text-sm text-gray-600 mb-2.5">Mehrere Angaben möglich. Nichts davon ist vorausgewählt.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {[
              {
                // Datenschutz und Impressum braucht jede Website, deshalb eine
                // Angabe. Shop-Texte stehen getrennt, weil sie nur betrifft,
                // wer online verkauft (Daniel, 11.12.2026).
                w: 'texte', titel: 'Datenschutzerklärung und Impressum',
                text: 'Erstellen und aktuell halten',
                mess: b && b.dsgvo + b.rechtstexte > 0
                  ? `gemessen: ${befunde(b.dsgvo + b.rechtstexte)} in Datenschutz und Pflichttexten` : '',
              },
              {
                w: 'shop', titel: 'Shop-Texte',
                text: 'AGB und Widerrufsbelehrung, wenn Sie online verkaufen',
                mess: '',
              },
              {
                w: 'barrierefreiheit', titel: 'Barrierefreiheit',
                text: 'Befunde beheben, auch ohne BFSG-Pflicht',
                mess: b && b.barrierefreiheit > 0 ? `gemessen: ${befunde(b.barrierefreiheit)}` : '',
              },
              {
                w: 'updates', titel: 'Update-Service',
                text: 'Laufend nachprüfen und melden, wenn sich etwas ändert',
                mess: '',
              },
            ].map((o) => {
              const an = antworten.wuensche.includes(o.w);
              return (
                <label
                  key={o.w}
                  className={`flex items-start gap-3 cursor-pointer rounded-xl border-2 p-3.5 transition-colors focus-within:ring-4 focus-within:ring-akzent-100 ${
                    an ? 'border-gray-900 bg-gray-50' : 'border-gray-200 bg-white hover:border-gray-400'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={an}
                    onChange={() => wunsch(o.w)}
                    className="mt-1 h-4 w-4 rounded border-gray-400 accent-gray-900"
                  />
                  <span>
                    <span className="block font-semibold text-gray-900 text-sm">{o.titel}</span>
                    <span className="block text-sm text-gray-600">{o.text}</span>
                    {o.mess && <span className="block text-xs text-gray-500 mt-0.5">{o.mess}</span>}
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
      </div>

      <div className="mt-8" aria-live="polite">
        {!bereit && (
          <p className="rounded-xl bg-gray-50 border border-gray-200 p-4 text-sm text-gray-700">
            {!messung
              ? 'Die Empfehlung erscheint hier, sobald die Messung fertig ist.'
              : 'Beantworten Sie die Fragen 1 und 2, dann erscheint hier die Empfehlung.'}
          </p>
        )}

        {bereit && fehler && !empfehlung && (
          <p className="rounded-xl bg-gray-50 border border-gray-200 p-4 text-sm text-gray-700">
            Die Empfehlung konnte gerade nicht berechnet werden. Die Tarife stehen weiter unten.
          </p>
        )}

        {bereit && empfehlung && (
          <div className="rounded-2xl border-2 border-akzent-400 p-5 sm:p-6">
            <p className="text-sm text-gray-600 mb-1">Empfehlung aus Messung und Angaben</p>
            <p className="font-heading text-3xl font-extrabold text-gray-900 mb-3">
              {empfehlung.tarif_name}{' '}
              <span className="text-lg font-semibold text-gray-600">{PREIS[empfehlung.tarif]}</span>
            </p>

            {empfehlung.gruende.map((g) => (
              <p key={g} className="text-gray-800 leading-relaxed mb-2">{g}</p>
            ))}
            {empfehlung.tarif === 'pro' && (
              <p className="text-gray-800 leading-relaxed mb-2">
                Zwei Bausteine einzeln kosten {zweiEinzeln} im Monat, Pro mit allen vier {PREIS_PRO}.
              </p>
            )}
            {empfehlung.tarif === 'agency' && (
              <p className="text-gray-800 leading-relaxed mb-2">
                Der Agentur-Tarif umfasst {AGENTUR_PROJEKTE} Websites.
              </p>
            )}

            {empfehlung.bausteine.length > 0 && (
              <ul className="mt-4 space-y-2.5">
                {empfehlung.bausteine.map((bs) => (
                  <li key={bs.id} className="flex items-start gap-2.5 text-sm text-gray-800 leading-relaxed">
                    <Check className="w-4 h-4 text-gray-900 flex-shrink-0 mt-0.5" aria-hidden="true" />
                    <span><span className="font-semibold">{bs.name}:</span> {bs.grund}</span>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-5 rounded-xl bg-gray-50 border border-gray-200 p-4">
              <p className="text-sm font-semibold text-gray-900 mb-1">{empfehlung.bfsg.label}</p>
              <p className="text-sm text-gray-700 leading-relaxed">{empfehlung.bfsg.text}</p>
            </div>

            {empfehlung.hinweise.length > 0 && (
              <ul className="mt-4 space-y-2">
                {empfehlung.hinweise.map((h) => (
                  <li key={h} className="flex items-start gap-2.5 text-sm text-gray-700 leading-relaxed">
                    <Info className="w-4 h-4 text-gray-500 flex-shrink-0 mt-0.5" aria-hidden="true" />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-6 flex flex-col sm:flex-row gap-2.5">
              <a
                href={ziel(empfehlung.register_pfad, empfehlung.tarif)}
                className="inline-flex items-center justify-center gap-2 bg-akzent-400 hover:bg-akzent-500 text-gray-900 font-semibold px-6 py-3 rounded-xl transition-colors"
              >
                {KNOPF[empfehlung.tarif]}
                <ArrowRight className="w-4 h-4" aria-hidden="true" />
              </a>
              {empfehlung.tarif !== 'free' && (
                <a
                  href={ziel('/register?plan=free', 'free')}
                  className="inline-flex items-center justify-center gap-2 bg-white hover:bg-gray-50 text-gray-900 font-semibold px-6 py-3 rounded-xl border-2 border-gray-200 transition-colors"
                >
                  Erst kostenlos starten
                </a>
              )}
            </div>
            <p className="text-xs text-gray-500 mt-4 leading-relaxed">
              {empfehlung.grundlage} Preise netto zzgl. Umsatzsteuer, monatlich kündbar.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
