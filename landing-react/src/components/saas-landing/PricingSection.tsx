'use client';
import React, { useState } from 'react';
import { Check, ArrowRight, Gauge, Sparkles } from 'lucide-react';
import { useHerkunft, mitHerkunft } from '@/lib/herkunft';
import {
  PREIS_START, PREIS_PRO, PREIS_PRO_JAHR, AGENTUR_PREIS_MONAT, AGENTUR_PREIS_JAHR, AGENTUR_PROJEKTE,
} from '@/components/kampagne/angebot';

const APP_URL = process.env.NEXT_PUBLIC_APP_URL || 'https://app.complyo.de';

type Plan = {
  id: string;
  name: string;
  price: string;
  period: string;
  note?: string;
  description: string;
  features: string[];
  cta: string;
  href: string;
  highlighted?: boolean;
};

const PLANS: Plan[] = [
  {
    id: 'free',
    name: 'Free',
    price: '0 €',
    period: '',
    description: 'Der volle Befund, ohne Kreditkarte.',
    features: [
      'Vollständiger Scan aller vier Säulen',
      'Ein Fix inklusive',
      'Cookie-Banner konfigurierbar – ohne Einbettungscode',
      'Rechtstexte und Barrierefreiheit als Scan und Vorschau',
    ],
    cta: 'Kostenlos starten',
    href: APP_URL + '/register?plan=free',
  },
  {
    // Technisch der Tarif "single" (eine Saeule, 29 EUR je Saeule). Seit der
    // Preisrunde vom 01.12.2026 heisst er "Start" und ist der Einstieg.
    id: 'single',
    name: 'Start',
    price: PREIS_START,
    period: '/Monat',
    description: 'Ein Thema, meist der Cookie-Banner.',
    features: [
      'Eine Säule vollständig freigeschaltet',
      'Wahlweise Cookie-Banner, Barrierefreiheit, Rechtstexte oder Monitoring',
      'Weitere Säulen je 29 € dazubuchen',
      'Monatlich kündbar',
    ],
    cta: 'Mit Start beginnen',
    href: APP_URL + '/register?plan=single&module=cookie',
  },
  {
    id: 'pro',
    name: 'Pro',
    price: PREIS_PRO,
    period: '/Monat',
    note: `oder ${PREIS_PRO_JAHR} im Jahr`,
    description: 'Alle vier Säulen für eine Domain.',
    features: [
      'Cookies, Barrierefreiheit, Datenschutz und Rechtstexte',
      'Einbettungscode für Cookie-Banner und Widget',
      'Unbegrenzte Fixes und laufendes Monitoring',
      'Lohnt ab der zweiten Säule',
    ],
    cta: 'Pro buchen',
    href: APP_URL + '/register?plan=pro',
    highlighted: true,
  },
  {
    id: 'agency',
    name: 'Agentur',
    price: AGENTUR_PREIS_MONAT,
    period: '/Monat',
    note: `oder ${AGENTUR_PREIS_JAHR} im Jahr`,
    description: 'Für alle, die fremde Websites betreuen.',
    features: [
      `${AGENTUR_PROJEKTE} Kundenwebsites inklusive, 12 € je Website`,
      'Voller Pro-Funktionsumfang je Projekt',
      `Erweiterbar um weitere ${AGENTUR_PROJEKTE} Projekte`,
      'Zentrale Übersicht über alle Domains',
    ],
    cta: 'Agentur buchen',
    href: APP_URL + '/register?plan=agency',
  },
];

/**
 * Eigener Einstieg in die Tarifauswahl, direkt ueber der Preistabelle
 * (Daniel, 11.12.2026). Vorher stand hier nur eine Textzeile mit Link; wer
 * auf die Preise schaut, hat sie kaum gesehen. Die Adresse geht per ?url= an
 * /bfsg-check/, dort startet der Scan sofort und die vier Fragen erscheinen
 * waehrend der Messung. Keine eigene Logik hier: Messung und Regeln bleiben
 * an einer Stelle (WebsiteScanner, backend/tarifwahl.py).
 */
function TarifEinstieg() {
  const [adresse, setAdresse] = useState('');
  const los = (e: React.FormEvent) => {
    e.preventDefault();
    const a = adresse.trim();
    window.location.href = a
      ? `/bfsg-check/?url=${encodeURIComponent(a)}#scanner`
      : '/bfsg-check/#scanner';
  };
  return (
    <div className="mb-8 rounded-2xl bg-white border-2 border-gray-200 p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center gap-6">
      <div className="flex-1">
        <div className="inline-flex items-center gap-2 bg-akzent-100 rounded-full px-3 py-1 mb-3">
          <Gauge className="w-4 h-4 text-akzent-700" aria-hidden="true" />
          <span className="text-xs font-semibold text-akzent-800 uppercase tracking-wide">Tarifauswahl</span>
        </div>
        <h3 className="font-heading text-2xl font-extrabold text-gray-900 mb-2">Welcher Tarif passt zu mir?</h3>
        <p className="text-gray-600 text-sm leading-relaxed max-w-xl">
          Gib deine Website ein. Complyo misst sie, stellt dir währenddessen vier Fragen
          (Cookie-Banner, BFSG, Rechtstexte, Update-Service) und empfiehlt dann einen Tarif mit Begründung.
          Das kann auch Free sein.
        </p>
      </div>
      <form onSubmit={los} className="flex flex-col sm:flex-row gap-2.5 lg:w-[30rem] flex-shrink-0">
        <label htmlFor="tarif-einstieg-url" className="sr-only">Adresse deiner Website</label>
        <input
          id="tarif-einstieg-url"
          type="text"
          inputMode="url"
          autoComplete="url"
          placeholder="deine-website.de"
          value={adresse}
          onChange={(e) => setAdresse(e.target.value)}
          className="flex-1 min-w-0 rounded-xl border-2 border-gray-200 bg-white px-4 py-3 text-gray-900 placeholder:text-gray-500 focus:border-akzent-600 focus:ring-4 focus:ring-akzent-100 outline-none"
        />
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-2 bg-gray-900 hover:bg-gray-800 text-white font-semibold px-6 py-3 rounded-xl transition-colors whitespace-nowrap"
        >
          Tarif finden
          <ArrowRight className="w-4 h-4" aria-hidden="true" />
        </button>
      </form>
    </div>
  );
}

export default function PricingSection({ kampagne }: { kampagne?: string } = {}) {
  // Herkunft (utm) reist mit in die Registrierung, damit ein Kauf seinem
  // Kanal zugeordnet werden kann. Siehe lib/herkunft.ts. Ohne utm-Angabe
  // traegt die Einstiegsseite ihre eigene Kennung ein (Startseite gegen
  // Anzeigenziel), sonst laesst sich der Kauf keiner Seite zuordnen.
  const gemessen = useHerkunft();
  const herkunft = new URLSearchParams(gemessen);
  if (kampagne && !herkunft.get('utm_campaign')) herkunft.set('utm_campaign', kampagne);
  return (
    <section id="preise" className="bg-gray-50 py-20 scroll-mt-16" aria-labelledby="preise-titel">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">

        <div className="text-center max-w-2xl mx-auto mb-14">
          <span className="text-xs font-semibold text-akzent-800 uppercase tracking-wide">Preise</span>
          <h2 id="preise-titel" className="font-heading text-3xl sm:text-4xl font-extrabold text-gray-900 mt-3 mb-4">
            Scannen ist kostenlos. Bezahlt wird erst das Beheben.
          </h2>
          <p className="text-gray-500 leading-relaxed">
            Du siehst zuerst, was auf deiner Website nicht stimmt – vollständig und ohne Zahlungsdaten.
            Erst wenn du die Befunde abstellen willst, wird ein Tarif fällig.
          </p>
        </div>

        <TarifEinstieg />

        {/* Der eine Ort fuer die Akzentfarbe als Flaeche: ein Rahmen um die
            Tarife, innen Karten in Weiss und Grau, nur Pro traegt Rand und Knopf. */}
        <div className="rounded-3xl border-2 border-akzent-400 bg-white p-4 sm:p-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 items-stretch">
          {PLANS.map((plan) => (
            <div
              key={plan.id}
              className={`relative flex flex-col rounded-2xl p-6 transition-shadow ${
                plan.highlighted
                  ? 'bg-white border-2 border-akzent-400 shadow-xl'
                  : 'bg-white border border-gray-200 hover:shadow-md'
              }`}
            >
              {plan.highlighted && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2 bg-akzent-400 text-gray-900 text-xs font-semibold px-3 py-1 rounded-full whitespace-nowrap">
                  Am häufigsten gewählt
                </div>
              )}

              <h3 className="text-lg font-bold text-gray-900">{plan.name}</h3>
              <p className="text-sm text-gray-500 mt-1 mb-5 min-h-[40px]">{plan.description}</p>

              <div className="mb-1 flex items-baseline gap-1">
                <span className="text-4xl font-extrabold text-gray-900">{plan.price}</span>
                <span className="text-sm text-gray-500">{plan.period}</span>
              </div>
              <p className="text-xs text-gray-500 mb-6 min-h-[16px]">{plan.note ?? ''}</p>

              <ul className="space-y-3 mb-8 flex-1">
                {plan.features.map((feature, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-sm text-gray-600">
                    <Check className="w-4 h-4 text-gray-400 flex-shrink-0 mt-0.5" />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>

              <a
                href={mitHerkunft(plan.href, herkunft)}
                className={`inline-flex items-center justify-center gap-2 w-full font-semibold px-5 py-3 rounded-xl transition-colors ${
                  plan.highlighted
                    ? 'bg-akzent-400 hover:bg-akzent-500 text-gray-900 shadow-md shadow-akzent-100'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700 border border-gray-200'
                }`}
              >
                {plan.cta}
                <ArrowRight className="w-4 h-4" />
              </a>
            </div>
          ))}
        </div>
        </div>

        <div className="mt-8 rounded-2xl bg-white border border-gray-200 text-gray-900 p-8 flex flex-col lg:flex-row lg:items-center gap-6">
          <div className="flex-1">
            <div className="inline-flex items-center gap-2 bg-gray-100 rounded-full px-3 py-1 mb-3">
              <Sparkles className="w-3.5 h-3.5 text-gray-600" />
              <span className="text-xs font-semibold uppercase tracking-wide">Expert-Paket</span>
            </div>
            <h3 className="text-2xl font-bold mb-2">Wir überarbeiten deine Website selbst.</h3>
            <p className="text-gray-600 text-sm leading-relaxed max-w-2xl">
              Kein Selbermachen: Wir setzen die Befunde auf deiner Seite um und übergeben sie mit Prüfnachweis.
              Einmalig 3.990 € netto, danach 29 € im Monat für laufende Updates, damit es auch so bleibt.
            </p>
            {/* Foerderhinweis bewusst im Konjunktiv: Programme aendern sich, und
                eine Zusage auf der Preisseite waere ein Werbeversprechen. */}
            <p className="text-gray-500 text-xs leading-relaxed max-w-2xl mt-3">
              <span className="font-semibold text-gray-700">Förderfähig?</span>{' '}
              Für kleine und mittlere Unternehmen kann eine BAFA-Beratungsförderung
              in Frage kommen — in den neuen Bundesländern mit einem höheren
              Fördersatz als in den alten. Ob das für dich gilt und in welcher Höhe,
              klären wir vorab gemeinsam; verbindlich entscheidet die BAFA.
            </p>
          </div>
          <a
            href="mailto:support@complyo.de?subject=Anfrage%20Expert-Paket"
            className="inline-flex items-center justify-center gap-2 bg-gray-900 text-white font-semibold px-6 py-3.5 rounded-xl hover:bg-gray-800 transition-colors flex-shrink-0"
          >
            Expert-Paket anfragen
            <ArrowRight className="w-4 h-4" />
          </a>
        </div>

        <p className="text-center text-xs text-gray-500 mt-6">
          Alle Preise zzgl. MwSt. · Abos monatlich kündbar · Zahlung per Karte und den im Checkout angezeigten Bezahlarten
        </p>
        {/* Die Klarstellung gehoert dorthin, wo bestellt wird — nicht nur in die
            AGB. Nur so ist vor Vertragsschluss erkennbar, dass sich das Angebot
            an Unternehmer richtet. */}
        <p className="text-center text-xs text-gray-500 mt-2">
          Unser Angebot richtet sich ausschließlich an Unternehmer im Sinne des § 14 BGB. Ein Verkauf an
          Verbraucher findet nicht statt.
        </p>
      </div>
    </section>
  );
}
