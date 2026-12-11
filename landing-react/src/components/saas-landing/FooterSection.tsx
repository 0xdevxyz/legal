'use client';
import React from 'react';
import { Logo } from '@/components/Logo';

export default function FooterSection() {
  return (
    <footer className="bg-white border-t border-gray-200 text-gray-500 pt-16 pb-8">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-10 mb-14">
          <div className="lg:col-span-1">
            <div className="mb-4">
              <Logo size="sm" variant="light" />
            </div>
            <p className="text-sm leading-relaxed mb-5">
              Die KI-Compliance-Plattform für Websites. DSGVO, Cookie-Recht und Barrierefreiheit: automatisch geprüft, repariert und dokumentiert.
            </p>
            <a
              href="/#preise"
              className="inline-flex items-center gap-2 bg-gray-900 hover:bg-gray-800 text-white text-sm font-semibold px-4 py-2 rounded-lg transition-colors"
            >
              Tarife ansehen
            </a>
          </div>

          <div>
            <h2 className="text-gray-900 font-semibold text-sm mb-4">Produkt</h2>
            <ul className="space-y-2.5 text-sm">
              {[
                { label: 'BFSG-Check', href: '/bfsg-check/' },
                { label: 'DSGVO-Check', href: '/dsgvo-website-check/' },
                { label: 'Cookie Checker', href: '/cookie-checker/' },
                { label: 'Barrierefreiheit testen', href: '/barrierefreiheit-website-testen/' },
                { label: 'Ratgeber', href: '/ratgeber/' },
              ].map((l, i) => (
                <li key={i}><a href={l.href} className="hover:text-gray-900 transition-colors">{l.label}</a></li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="text-gray-900 font-semibold text-sm mb-4">Rechtliches</h2>
            <ul className="space-y-2.5 text-sm">
              {[
                { label: 'Impressum', href: '/impressum/' },
                { label: 'Datenschutz', href: '/datenschutz/' },
                { label: 'Cookie-Richtlinie', href: '/cookie-richtlinie/' },
                { label: 'AGB', href: '/agb/' },
                { label: 'Auftragsverarbeitung', href: '/avv/' },
              ].map((l, i) => (
                <li key={i}><a href={l.href} className="hover:text-gray-900 transition-colors">{l.label}</a></li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="text-gray-900 font-semibold text-sm mb-4">Kontakt</h2>
            <ul className="space-y-2.5 text-sm">
              <li><a href="mailto:support@complyo.de" className="hover:text-gray-900 transition-colors">support@complyo.de</a></li>
              <li><a href="/fernwartung/" className="hover:text-gray-900 transition-colors">Fernwartung</a></li>
            </ul>
          </div>
        </div>

        <div className="border-t border-gray-200 pt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <p className="text-xs">© {new Date().getFullYear()} Complyo. Alle Rechte vorbehalten.</p>
          <p className="text-xs">
            <a href="https://loqal.io/" className="hover:text-gray-900 transition-colors">Webdesign: loqal</a>
            <span aria-hidden="true"> · </span>Made with ♥ in Germany
          </p>
        </div>
      </div>
    </footer>
  );
}
