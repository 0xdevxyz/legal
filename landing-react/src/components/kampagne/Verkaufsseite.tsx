'use client';
import React from 'react';
import {
  ShieldCheck, Eye, Cookie, FileText, Gauge, ArrowDown, Search,
} from 'lucide-react';
import Erklaervideo from '@/components/Erklaervideo';
import AgenturAbschnitt from './AgenturAbschnitt';
import PricingSection from '@/components/saas-landing/PricingSection';

/**
 * Die Verkaufsseite: Startseite "/" und Anzeigenziel "/early-access".
 *
 * Seit dem 01.12.2026 (Preisrunde Variante A, Entscheidung Daniel) verkauft
 * die Startseite direkt: Scan-Eingabe oben (aus PR #55), darunter die Tarife
 * Start 29 €, Pro 59 €, Agentur 299 € mit Kaufknopf. Bis dahin stand hier die
 * Early-Access-Warteliste; sie hatte am 30.11.2026 null bestätigte Plätze.
 *
 * Die Kennung kommt von aussen, weil dieselbe Seite an zwei Stellen steht.
 * Sie reist als utm_campaign mit in die Registrierung, wenn der Besucher
 * keine eigene utm-Angabe mitbringt (siehe PricingSection).
 */
import { PREIS_START, PREIS_PRO, AGENTUR_PREIS_MONAT, AGENTUR_PROJEKTE } from './angebot';

const SAEULEN = [
  {
    icon: Eye,
    titel: 'Barrierefreiheit',
    text: 'Kontraste, Alt-Texte, Tastaturbedienung und Formularbeschriftungen nach WCAG 2.1 AA.',
  },
  {
    icon: Cookie,
    titel: 'Cookies und Einwilligung',
    text: 'Welche Dienste vor der Einwilligung laden, und ob der Banner das abbildet.',
  },
  {
    icon: ShieldCheck,
    titel: 'Datenschutz',
    text: 'Eingebundene Drittdienste, Datenabflüsse und was die Erklärung davon abdeckt.',
  },
  {
    icon: FileText,
    titel: 'Rechtstexte',
    text: 'Impressum, Datenschutzerklärung und Widerruf auf Vollständigkeit geprüft.',
  },
];

const FAQ = [
  {
    q: 'Was kostet Complyo?',
    a: `Der Scan ist kostenlos. Start kostet ${PREIS_START} im Monat für eine Säule, meist den Cookie-Banner. Pro kostet ${PREIS_PRO} im Monat für alle vier Säulen einer Website. Agenturen zahlen ${AGENTUR_PREIS_MONAT} im Monat für ${AGENTUR_PROJEKTE} Kundenwebsites. Alle Preise netto zzgl. Umsatzsteuer.`,
  },
  {
    q: 'Start oder Pro?',
    a: `Start lohnt, wenn ein Thema drückt, etwa der Cookie-Banner. Sobald du zwei Säulen brauchst, ist Pro günstiger: zwei Säulen kosten 58 €, Pro mit allen vier ${PREIS_PRO}.`,
  },
  {
    q: 'Wie lange bin ich gebunden?',
    a: 'Alle Abos sind monatlich kündbar. Pro und Agentur gibt es auch im Jahresabo, dann zahlst du zehn statt zwölf Monate.',
  },
  {
    q: 'Gibt es einen Tarif für Agenturen?',
    a: `Ja. Der Agentur-Tarif umfasst ${AGENTUR_PROJEKTE} Kundenwebsites mit vollem Pro-Umfang für ${AGENTUR_PREIS_MONAT} im Monat, also 12 € je Website, mit einer Übersicht über alle Domains und einem Prüfnachweis je Kunde.`,
  },
  {
    q: 'Ersetzt complyo eine Rechtsberatung?',
    a: 'Nein. Complyo prüft technisch messbare Anforderungen, behebt sie und dokumentiert, was gemessen wurde. Ob dein Unternehmen im Einzelfall unter eine bestimmte Pflicht fällt, ist eine Rechtsfrage und bleibt bei deinem Anwalt.',
  },
];

export default function Verkaufsseite({
  kampagne = 'ea100-bfsg',
}: {
  kampagne?: string;
}) {

  return (
    <main id="inhalt" tabIndex={-1} className="font-sans antialiased bg-white" data-kampagne={kampagne}>

      {/* ---------------------------------------------------------------- */}
      <section className="relative pt-28 pb-14 overflow-hidden bg-[radial-gradient(ellipse_70%_60%_at_85%_0%,#FFF1D2_0%,rgba(255,241,210,0)_70%),linear-gradient(180deg,#FFFCF5_0%,#FFFFFF_100%)]">
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">


          {/* Zwei Spalten ab lg. Im DOM steht der Textblock samt Formular
              zuerst, das Video danach: auf dem Handy faellt die Seite damit auf
              Text, Formular, Video zusammen — der Eintrag bleibt oben, statt
              hinter ein 60-Sekunden-Video zu rutschen, das bei bezahltem
              Traffic die Haelfte der Besucher gar nicht erst zu Ende sieht. */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-10 lg:gap-14 items-center">
            <div>

          <h1 className="font-heading text-4xl sm:text-5xl font-extrabold leading-[1.1] mb-5">
            <span className="text-akzent-600">Seit Juni 2025 gilt das BFSG.</span>{' '}
            <span className="text-gray-900">Complyo findet die Lücken auf deiner Website – und schließt sie.</span>
          </h1>

          <p className="text-lg text-gray-600 leading-relaxed mb-3">
            Barrierefreiheit, Cookies, Datenschutz und Rechtstexte: ein Scan zeigt, was nicht
            stimmt. Die Reparatur passiert im Werkzeug, und jede Änderung wird danach im Browser
            nachgemessen – damit du belegen kannst, was du getan hast.
          </p>

          {/* Scan vor Angebot (seit 10.11.2026): Wer erst sehen will, was auf
              der eigenen Website nicht stimmt, gibt hier die Adresse ein und
              landet auf der Ergebnisseite (/bfsg-check?url=...), die vom
              Befund bis zum Preis durchfuehrt. Natives GET-Formular, laeuft
              auch ohne JavaScript. Seit dem 01.12.2026 der Hauptweg; die
              Tarife stehen weiter unten mit Kaufknopf. */}
          <form
            action="/bfsg-check"
            method="get"
            className="flex flex-col sm:flex-row gap-2 mb-6"
            aria-label="Website kostenlos prüfen"
          >
            <label htmlFor="start-scan-url" className="sr-only">Adresse deiner Website</label>
            <input
              id="start-scan-url"
              name="url"
              type="text"
              inputMode="url"
              autoComplete="url"
              placeholder="deine-website.de"
              required
              className="flex-1 px-4 py-3 rounded-xl border-2 border-gray-200 bg-white text-gray-900 placeholder-gray-400 focus:border-akzent-600 focus:ring-4 focus:ring-akzent-100 outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-2 px-5 py-3 bg-akzent-400 hover:bg-akzent-500 text-gray-900 font-semibold rounded-xl transition-colors whitespace-nowrap"
            >
              <Search className="w-4 h-4" aria-hidden="true" />
              Erst prüfen, kostenlos
            </button>
          </form>

          <p className="text-lg text-gray-900 font-semibold leading-relaxed mb-3">
            Ab {PREIS_START} im Monat, alle vier Säulen für {PREIS_PRO}. Monatlich kündbar.
          </p>
          <p className="text-sm text-gray-600">
            Schon entschieden?{' '}
            <a href="#preise" className="font-semibold text-akzent-800 underline underline-offset-2 hover:text-akzent-900">
              Tarife ansehen und buchen
            </a>
            . Preise netto zzgl. Umsatzsteuer.
          </p>
            </div>

            <div className="w-full max-w-[520px] mx-auto lg:mx-0 lg:justify-self-end">
              <Erklaervideo />
            </div>
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- */}
      {/* Foto-Band: dasselbe Motiv und dieselben drei Aussagen wie auf den
          Anmeldeseiten, damit Landing, Registrierung und Konto zusammengehoeren.
          Das Foto liegt lokal unter /login, nichts kommt von Fremdservern. */}
      <section className="px-4 sm:px-6 lg:px-8 pb-6" aria-labelledby="band-titel">
        <div className="relative max-w-7xl mx-auto overflow-hidden rounded-[28px] min-h-[380px] flex items-end bg-[#1a0f06]">
          <div
            className="absolute inset-0 bg-cover bg-center"
            style={{ backgroundImage: "url('/login/plate.jpg')" }}
            aria-hidden="true"
          />
          <div
            className="absolute inset-0 bg-gradient-to-t from-[rgba(20,10,0,0.78)] via-[rgba(20,10,0,0.25)] to-transparent"
            aria-hidden="true"
          />
          <div className="relative p-8 sm:p-12 lg:p-14 w-full grid gap-8 lg:grid-cols-[1.2fr_1fr] items-end">
            <h2 id="band-titel" className="font-heading text-4xl sm:text-5xl lg:text-6xl font-semibold leading-[1.08] text-white">
              Prüfen. Beheben.<br />Nachweisen.
            </h2>
            <div>
              <p className="text-white/90 text-lg leading-relaxed mb-5">
                Complyo misst, was deine Website heute tatsächlich lädt, und zeigt, was sich davon beheben lässt.
              </p>
              <a
                href="#preise"
                className="inline-flex items-center gap-2 bg-akzent-400 hover:bg-akzent-300 text-[#161515] font-semibold px-6 py-3.5 rounded-xl transition-colors"
              >
                Tarife ansehen
                <ArrowDown className="w-4 h-4" aria-hidden="true" />
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- */}
      <section className="py-16 bg-akzent-50/60">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <h2 className="font-heading text-3xl font-extrabold text-gray-900 mb-3">
            Vier Bereiche, ein Scan
          </h2>
          <p className="text-gray-600 mb-10 max-w-2xl leading-relaxed">
            Die meisten Werkzeuge prüfen eines davon und liefern eine Liste. Complyo prüft alle
            vier und arbeitet die Befunde ab.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            {SAEULEN.map(({ icon: Icon, titel, text }) => (
              <div key={titel} className="bg-white rounded-2xl border border-akzent-100 p-6 shadow-[0_6px_24px_-14px_rgba(245,154,8,0.35)]">
                <div className="inline-flex items-center justify-center w-10 h-10 rounded-xl bg-akzent-100 mb-3">
                  <Icon className="w-5 h-5 text-akzent-700" aria-hidden="true" />
                </div>
                <h3 className="font-bold text-gray-900 mb-1.5">{titel}</h3>
                <p className="text-sm text-gray-600 leading-relaxed">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- */}
      <section className="py-16">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="rounded-2xl border border-akzent-200 bg-white p-8">
            <div className="inline-flex items-center gap-2 bg-akzent-100 rounded-full px-3 py-1 mb-4">
              <Gauge className="w-4 h-4 text-akzent-700" aria-hidden="true" />
              <span className="text-xs font-semibold text-akzent-800 uppercase tracking-wide">
                Nachgemessen, nicht behauptet
              </span>
            </div>

            <h2 className="font-heading text-2xl sm:text-3xl font-extrabold text-gray-900 mb-4">
              289 Pflicht-Verstöße gefunden. 32 blieben übrig.
            </h2>

            <p className="text-gray-600 leading-relaxed mb-4">
              Gemessen an 24 echten Kundenwebsites im August 2026, in einem Durchlauf: Complyo hat
              89 Prozent der automatisiert prüfbaren Pflicht-Verstöße nach WCAG 2.1 AA behoben.
              Nachgemessen wurde im Browser, nach der Reparatur.
            </p>

            <p className="text-sm text-gray-500 leading-relaxed">
              Was diese Zahl nicht sagt: Ein automatischer Test erfasst je nach Studie ein Drittel
              bis die Hälfte aller Barrieren. Ob eine Bildbeschreibung inhaltlich taugt oder sich
              eine Seite mit dem Screenreader gut bedienen lässt, beurteilt ein Mensch. Complyo
              nimmt dir den messbaren Teil ab und sagt dir, wo der Rest anfängt.
            </p>
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- */}
      {/* Die Tarife stehen nach dem Nachweis: dort, wo jemand entschieden hat,
          dass das Werkzeug taugt. Der Agentur-Abschnitt danach erklaert,
          warum sich der Agentur-Tarif fuer betreute Kundenseiten rechnet. */}
      <PricingSection kampagne={kampagne} />
      <AgenturAbschnitt />

      {/* ---------------------------------------------------------------- */}
      <section className="py-16">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8">
          <h2 className="font-heading text-3xl font-extrabold text-gray-900 mb-10">
            Häufige Fragen
          </h2>
          <dl className="space-y-8">
            {FAQ.map(({ q, a }) => (
              <div key={q}>
                <dt className="font-bold text-gray-900 mb-2">{q}</dt>
                <dd className="text-gray-600 leading-relaxed">{a}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* ---------------------------------------------------------------- */}
      <section className="py-16 bg-akzent-50/60">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <div className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-akzent-400 mb-4">
            <ArrowDown className="w-5 h-5 text-[#161515]" aria-hidden="true" />
          </div>
          <h2 className="font-heading text-3xl font-extrabold text-gray-900 mb-3">
            Erst prüfen, dann entscheiden
          </h2>
          <p className="text-gray-600 mb-8 leading-relaxed">
            Der Scan ist kostenlos und braucht keine Zahlungsdaten. Du siehst, was auf deiner
            Website nicht stimmt, und entscheidest danach, ob du es mit Complyo behebst.
          </p>
          <form
            action="/bfsg-check"
            method="get"
            className="flex flex-col sm:flex-row gap-2 bg-white rounded-2xl border border-akzent-100 shadow-[0_10px_40px_-12px_rgba(245,154,8,0.28)] p-4 text-left"
            aria-label="Website kostenlos prüfen"
          >
            <label htmlFor="ende-scan-url" className="sr-only">Adresse deiner Website</label>
            <input
              id="ende-scan-url"
              name="url"
              type="text"
              inputMode="url"
              autoComplete="url"
              placeholder="deine-website.de"
              required
              className="flex-1 px-4 py-3 rounded-xl border-2 border-gray-200 bg-white text-gray-900 placeholder-gray-400 focus:border-akzent-600 focus:ring-4 focus:ring-akzent-100 outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-2 px-5 py-3 bg-akzent-400 hover:bg-akzent-500 text-gray-900 font-semibold rounded-xl transition-colors whitespace-nowrap"
            >
              <Search className="w-4 h-4" aria-hidden="true" />
              Website prüfen
            </button>
          </form>
          <p className="text-xs text-gray-500 mt-6">
            Alle Preise netto zzgl. gesetzlicher Umsatzsteuer.
          </p>
        </div>
      </section>
    </main>
  );
}
