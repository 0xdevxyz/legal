'use client';

import React from 'react';
import Link from 'next/link';
import { ArrowLeft, CheckCircle2, Clock, Lock, ShieldCheck } from 'lucide-react';
import WebsiteScanner from './WebsiteScanner';

export interface CheckPageSection {
  heading: string;
  body: string[];
  /** Optionale Tabelle unter dem Text (z. B. Cookie-Kategorien). */
  table?: { caption: string; head: string[]; rows: string[][] };
}

export interface CheckPageFaq {
  q: string;
  a: string;
}

export interface CheckPageProps {
  h1: string;
  lead: string;
  bullets: string[];
  sections: CheckPageSection[];
  faq: CheckPageFaq[];
  related: { href: string; label: string }[];
  /** Weitere strukturierte Daten neben FAQPage (z. B. WebApplication). */
  jsonLd?: Record<string, unknown>[];
}

/**
 * Gemeinsames Layout der Check-Landingpages (/dsgvo-website-check, /bfsg-check,
 * /barrierefreiheit-website-testen).
 *
 * Aufbau folgt der Suchintention: Das Tool steht oben, der erklaerende Text
 * darunter. Wer nach "... check" sucht, will pruefen, nicht lesen.
 */
export default function CheckPage({ h1, lead, bullets, sections, faq, related, jsonLd = [] }: CheckPageProps) {
  const faqJsonLd = {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faq.map(({ q, a }) => ({
      '@type': 'Question',
      name: q,
      acceptedAnswer: { '@type': 'Answer', text: a },
    })),
  };

  return (
    <main id="inhalt" tabIndex={-1} className="min-h-screen bg-white">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqJsonLd) }}
      />
      {jsonLd.map((daten, i) => (
        <script
          key={i}
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(daten) }}
        />
      ))}

      <div className="container mx-auto px-4 pt-28 pb-12 max-w-4xl">
        <Link
          href="/"
          className="inline-flex items-center gap-2 text-akzent-700 hover:text-akzent-800 mb-8 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Zurück zur Startseite
        </Link>

        <div className="mb-10">
          <h1 className="text-4xl md:text-5xl font-bold text-gray-900 mb-4">{h1}</h1>
          <p className="text-lg text-gray-700 leading-relaxed">{lead}</p>

          <ul className="mt-6 grid gap-3 sm:grid-cols-2">
            {bullets.map((b) => (
              <li key={b} className="flex items-start gap-2 text-gray-700">
                <CheckCircle2 className="w-5 h-5 text-gray-400 mt-0.5 flex-shrink-0" />
                <span>{b}</span>
              </li>
            ))}
          </ul>

          <div className="mt-6 flex flex-wrap gap-4 text-sm text-gray-600">
            <span className="inline-flex items-center gap-1.5">
              <Clock className="w-4 h-4 text-gray-400" /> Ergebnis in unter einer Minute
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="w-4 h-4 text-gray-400" /> Keine Anmeldung nötig
            </span>
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-gray-400" /> Kostenlos
            </span>
          </div>
        </div>

        <section aria-label="Website prüfen" className="mb-14">
          <WebsiteScanner />
        </section>

        <div className="space-y-10">
          {sections.map((s) => (
            <section key={s.heading} className="bg-white rounded-xl border border-gray-200 p-8">
              <h2 className="text-2xl font-bold text-gray-900 mb-4">{s.heading}</h2>
              <div className="space-y-4 text-gray-700 leading-relaxed">
                {s.body.map((p, i) => (
                  <p key={i}>{p}</p>
                ))}
              </div>
              {s.table && (
                <div className="mt-6 overflow-x-auto">
                  <table className="w-full text-sm text-left border-collapse">
                    <caption className="sr-only">{s.table.caption}</caption>
                    <thead>
                      <tr className="border-b-2 border-gray-200">
                        {s.table.head.map((h) => (
                          <th key={h} scope="col" className="py-2 pr-4 font-semibold text-gray-900">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {s.table.rows.map((zeile, i) => (
                        <tr key={i} className="border-b border-gray-100 align-top">
                          {zeile.map((zelle, j) => (
                            j === 0
                              ? <th key={j} scope="row" className="py-2 pr-4 font-semibold text-gray-900">{zelle}</th>
                              : <td key={j} className="py-2 pr-4 text-gray-700">{zelle}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ))}

          <section className="bg-white rounded-xl border border-gray-200 p-8">
            <h2 className="text-2xl font-bold text-gray-900 mb-6">Häufige Fragen</h2>
            <dl className="space-y-6">
              {faq.map(({ q, a }) => (
                <div key={q}>
                  <dt className="font-semibold text-gray-900 mb-1">{q}</dt>
                  <dd className="text-gray-700 leading-relaxed">{a}</dd>
                </div>
              ))}
            </dl>
          </section>

          {related.length > 0 && (
            <section className="bg-white rounded-xl border border-gray-200 p-8">
              <h2 className="text-2xl font-bold text-gray-900 mb-4">Weitere Prüfungen</h2>
              <ul className="space-y-2">
                {related.map(({ href, label }) => (
                  <li key={href}>
                    <Link href={href} className="text-akzent-700 hover:text-akzent-800 hover:underline">
                      {label}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </main>
  );
}
