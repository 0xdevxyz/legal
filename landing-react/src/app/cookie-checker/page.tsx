import type { Metadata } from 'next';
import CheckPage from '@/components/landing/CheckPage';

/**
 * /cookie-checker/ (Entscheidung Daniel 30.11.2026, Punkt 20).
 *
 * Keyword-Recherche 01.12.2026 (complyo-work/vertrieb-2026-12/
 * cookie-checker-keywords.md): "cookie checker" Ø 480 Suchen/Monat, KD 13;
 * daneben "cookie scanner" 320, "website cookie checker" 140, "website auf
 * cookies prüfen" 30, "cookie banner check" 30. Kein "DSGVO" im Title: das
 * Wort gehört /dsgvo-website-check/, sonst konkurrieren beide Seiten.
 *
 * Haftungslinie: Die Seite beschreibt nur, was der Scanner misst. Er ruft die
 * Seite einmal auf, ohne einzuwilligen, und hält fest, welche Tracking- und
 * Drittdienste dabei laden; dazu bewertet er den Banner (Ablehnen-Knopf,
 * Gestaltung, vorausgewählte Kategorien, Widerruf). Er klickt NICHT auf
 * "Akzeptieren". Deshalb steht hier nirgends "vor und nach der
 * Einwilligung", auch wenn die Wettbewerber es so formulieren.
 */
export const metadata: Metadata = {
  title: 'Cookie Checker: Website auf Cookies prüfen | Complyo',
  description:
    'Kostenloser Cookie Checker: URL eingeben und sehen, welche Tracking-Dienste Ihre Website vor der Einwilligung lädt und wie Ihr Cookie-Banner abschneidet.',
  keywords:
    'Cookie Checker, Cookie Scanner, Website Cookie Checker, Website auf Cookies prüfen, Cookies prüfen, Cookie Banner Check, Cookie Consent Checker',
  alternates: { canonical: '/cookie-checker/' },
  openGraph: {
    title: 'Cookie Checker: Website auf Cookies prüfen',
    description:
      'Welche Tracking-Dienste lädt Ihre Website, bevor jemand zugestimmt hat? Kostenlos prüfen, ohne Anmeldung.',
    url: 'https://complyo.de/cookie-checker/',
    type: 'website',
  },
};

const ANWENDUNG = {
  '@context': 'https://schema.org',
  '@type': 'WebApplication',
  name: 'Complyo Cookie Checker',
  url: 'https://complyo.de/cookie-checker/',
  applicationCategory: 'BusinessApplication',
  operatingSystem: 'Webbrowser',
  inLanguage: 'de',
  description:
    'Ruft eine Website auf, ohne einzuwilligen, und zeigt, welche Tracking- und Drittdienste dabei laden. Prüft außerdem den Cookie-Banner.',
  offers: { '@type': 'Offer', price: '0', priceCurrency: 'EUR' },
  provider: { '@type': 'Organization', name: 'Complyo', url: 'https://complyo.de/' },
};

const BROTKRUMEN = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Complyo', item: 'https://complyo.de/' },
    { '@type': 'ListItem', position: 2, name: 'Cookie Checker', item: 'https://complyo.de/cookie-checker/' },
  ],
};

export default function Page() {
  return (
    <CheckPage
      h1="Cookie Checker: Was lädt Ihre Website vor der Einwilligung?"
      lead="Geben Sie die Adresse Ihrer Website ein. Der Cookie Checker ruft die Seite so auf wie ein neuer Besucher, der noch nichts angeklickt hat, und zeigt, welche Tracking- und Drittdienste dabei schon laden. Dazu prüft er Ihren Cookie-Banner. Kostenlos und ohne Anmeldung."
      bullets={[
        'Tracking-Dienste, die vor jeder Auswahl laden',
        'Cookie-Banner vorhanden und erkannt',
        'Ablehnen-Knopf vorhanden und gleichwertig gestaltet',
        'Vorausgewählte Kategorien und Widerruf der Einwilligung',
      ]}
      jsonLd={[ANWENDUNG, BROTKRUMEN]}
      sections={[
        {
          heading: 'Was der Cookie Checker misst',
          body: [
            'Vor der Einwilligung: Der Check öffnet Ihre Seite in einem echten Browser und klickt nichts an. Er hält fest, welche Anfragen an fremde Server dabei rausgehen, und gleicht sie mit einem Katalog bekannter Tracking- und Werbedienste ab, etwa Analyse-Werkzeuge, Werbe-Pixel oder Tag-Manager. Lädt einer davon, bevor jemand zugestimmt hat, steht er im Ergebnis mit Namen.',
            'Der Cookie-Banner: Der Check sucht nach einem Banner und liest seine Knöpfe aus. Gibt es einen Knopf zum Ablehnen? Ist er so sichtbar wie der Knopf zum Akzeptieren, oder deutlich kleiner und blasser? Sind Kategorien wie Statistik oder Marketing schon vorausgewählt? Lässt sich die Einwilligung später widerrufen?',
            'Was der Check nicht tut: Er klickt nicht auf „Akzeptieren“ und misst danach nicht weiter. Das Ergebnis zeigt also, was ein Besucher bekommt, der noch nicht entschieden hat. Genau dieser Zustand ist der, auf den es beim Einwilligungserfordernis ankommt.',
          ],
        },
        {
          heading: 'So läuft der Cookie Check ab',
          body: [
            '1. Adresse eingeben. Es reicht die Domain, etwa ihre-firma.de.',
            '2. Der Check ruft die Seite auf, wartet, bis sie geladen hat, und protokolliert die Anfragen. Das dauert meist unter einer Minute.',
            '3. Sie sehen, welche Dienste vor der Einwilligung geladen wurden und was am Banner auffällt. Jeder Befund nennt, was gemessen wurde, nicht nur ein Urteil.',
          ],
        },
        {
          heading: 'Das Ergebnis lesen: Cookie-Kategorien im Überblick',
          body: [
            'Die meisten Banner ordnen Cookies und Dienste in vier Gruppen. Nach § 25 TDDDG braucht das Speichern und Auslesen von Informationen auf dem Gerät des Besuchers eine Einwilligung, es sei denn, es ist für den gewünschten Dienst unbedingt erforderlich. Wo diese Grenze im Einzelfall verläuft, ist eine Rechtsfrage; die Tabelle zeigt die übliche Zuordnung.',
          ],
          table: {
            caption: 'Übliche Cookie-Kategorien und ob sie eine Einwilligung brauchen',
            head: ['Kategorie', 'Beispiel', 'Einwilligung in der Regel nötig?'],
            rows: [
              ['Notwendig', 'Warenkorb, Login, Speichern der Banner-Auswahl', 'Nein'],
              ['Präferenzen', 'Sprachauswahl, gespeicherte Ansicht', 'Je nach Zweck'],
              ['Statistik', 'Besucherzählung mit einem Analyse-Werkzeug', 'Ja'],
              ['Marketing', 'Werbe-Pixel, Remarketing, Tracking über Seiten hinweg', 'Ja'],
            ],
          },
        },
        {
          heading: 'Typische Befunde auf Websites',
          body: [
            'Ein Analyse-Werkzeug oder ein Tag-Manager lädt sofort beim Seitenaufruf, weil er direkt im Seitenkopf eingebunden ist und nicht über den Banner gesteuert wird.',
            'Ein eingebettetes Video oder eine Karte lädt Inhalte vom Server des Anbieters, bevor der Besucher etwas ausgewählt hat. Dabei wird die IP-Adresse übertragen, auch wenn noch kein Cookie gesetzt ist.',
            'Der Banner hat nur „Akzeptieren“ und „Einstellungen“, aber keinen Knopf zum Ablehnen auf der ersten Ebene, oder der Ablehnen-Link ist klein und grau neben einem großen farbigen Akzeptieren-Knopf.',
          ],
        },
        {
          heading: 'Cookies selbst im Browser prüfen',
          body: [
            'In Chrome und Edge öffnen Sie mit F12 die Entwicklertools. Im Reiter „Anwendung“ stehen unter „Speicher“ die Cookies und der lokale Speicher der Seite, im Reiter „Netzwerk“ jede Anfrage an fremde Server. In Firefox heißt der Reiter für Cookies „Web-Speicher“.',
            'Wichtig ist der Zeitpunkt: Löschen Sie vorher die Cookies der Seite oder nutzen Sie ein privates Fenster, und schauen Sie nach, bevor Sie im Banner etwas anklicken. Der Cookie Checker macht genau das automatisch und gleicht die Anfragen mit bekannten Tracking-Diensten ab.',
          ],
        },
        {
          heading: 'Cookie Checker, Cookie Scanner, Consent-Tool: was ist was?',
          body: [
            'Cookie Checker und Cookie Scanner meinen meist dasselbe: ein Werkzeug, das eine Website aufruft und auflistet, was sie lädt und speichert. Ein Consent-Tool oder Cookie-Banner ist das Gegenstück auf Ihrer Website: Es fragt die Einwilligung ab und lädt Dienste erst danach.',
            'Der Check zeigt, ob beides zusammenpasst. Lädt ein Dienst trotz Banner vor der Auswahl, ist er am Banner vorbei eingebunden.',
          ],
        },
        {
          heading: 'Grenzen des Checks',
          body: [
            'Geprüft wird die eingegebene Seite zum Zeitpunkt des Checks. Bereiche hinter einem Login, Formulare nach dem Absenden oder Dienste, die nur auf einzelnen Unterseiten laden, sieht der kostenlose Check nicht. Im Konto prüft Complyo weitere Unterseiten und wiederholt die Messung regelmäßig.',
            'Der Check misst, was technisch passiert. Ob eine bestimmte Verarbeitung in Ihrem Fall zulässig ist, ist eine Rechtsfrage und gehört zu Ihrer Datenschutzbeauftragten oder Ihrem Anwalt.',
          ],
        },
        {
          heading: 'Nach dem Check: Cookie-Banner mit Complyo einrichten',
          body: [
            'Hat der Check Dienste gefunden, die vor der Einwilligung laden, richten Sie in Complyo einen Cookie-Banner ein, der diese Dienste erst nach der Zustimmung startet. Danach lassen Sie den Check erneut laufen und sehen, ob die Dienste aus der Liste vor der Einwilligung verschwunden sind. Der Tarif Start mit dem Cookie-Banner kostet 29 € im Monat, monatlich kündbar.',
          ],
        },
      ]}
      faq={[
        {
          q: 'Was ist ein Cookie Checker?',
          a: 'Ein Werkzeug, das eine Website aufruft und festhält, welche Cookies, Tracking- und Drittdienste sie lädt. Der Complyo Cookie Checker schaut dabei auf den Moment vor der Einwilligung und prüft zusätzlich den Cookie-Banner.',
        },
        {
          q: 'Wie kann ich prüfen, ob eine Website Cookies verwendet?',
          a: 'Am schnellsten mit dem Cookie Checker oben: Adresse eingeben, Ergebnis abwarten. Von Hand geht es über die Entwicklertools des Browsers (F12, Reiter „Anwendung“ und „Netzwerk“), am besten in einem privaten Fenster und bevor Sie im Banner etwas anklicken.',
        },
        {
          q: 'Welche Cookies dürfen vor der Einwilligung gesetzt werden?',
          a: 'Nach § 25 TDDDG ohne Einwilligung nur solche, die für den vom Besucher gewünschten Dienst unbedingt erforderlich sind, etwa für den Warenkorb, den Login oder das Speichern der Banner-Auswahl. Statistik und Marketing gehören in der Regel nicht dazu. Die Einordnung im Einzelfall ist eine Rechtsfrage.',
        },
        {
          q: 'Wie finde ich Cookies auf meiner Website ohne Tool?',
          a: 'Öffnen Sie Ihre Seite in einem privaten Fenster, drücken Sie F12 und schauen Sie in Chrome unter „Anwendung“ > „Cookies“, in Firefox unter „Web-Speicher“. Im Reiter „Netzwerk“ sehen Sie, welche fremden Server angefragt werden. Wichtig: nachsehen, bevor Sie im Banner etwas anklicken.',
        },
        {
          q: 'Braucht meine Website ein Cookie-Banner, wenn keine Cookies gesetzt werden?',
          a: 'Nicht unbedingt. Achten Sie aber darauf, dass auch Dienste ohne Cookies Daten übertragen können, etwa eingebettete Videos, Karten oder Schriften von fremden Servern. Mehr dazu im Ratgeber zur Cookie-Banner-Pflicht.',
        },
        {
          q: 'Erkennt der Check auch, ob mein Cookie-Banner funktioniert?',
          a: 'Teilweise. Er prüft, ob ein Banner erkannt wird, ob es einen gleichwertigen Ablehnen-Knopf gibt, ob Kategorien vorausgewählt sind und ob sich die Einwilligung widerrufen lässt. Und er zeigt, ob Tracking-Dienste schon vor jeder Auswahl laden, also am Banner vorbei. Was nach einem Klick auf „Akzeptieren“ passiert, misst er nicht.',
        },
        {
          q: 'Ist der Cookie Check kostenlos?',
          a: 'Ja. Der Check ist kostenlos und ohne Anmeldung nutzbar. Wer die Befunde beheben will, richtet in Complyo einen Cookie-Banner ein; der Tarif Start kostet 29 € im Monat.',
        },
        {
          q: 'Ersetzt der Cookie Check eine rechtliche Prüfung?',
          a: 'Nein. Der Check misst, was technisch passiert, und liefert damit eine belastbare Ausgangslage. Die rechtliche Bewertung Ihres Einzelfalls bleibt bei Datenschutzbeauftragten oder Anwälten.',
        },
      ]}
      related={[
        { href: '/dsgvo-website-check/', label: 'DSGVO-Website-Check: Datenschutz der ganzen Website prüfen' },
        { href: '/ratgeber/cookie-banner-pflicht/', label: 'Ratgeber: Wann ist ein Cookie-Banner Pflicht?' },
        { href: '/ratgeber/wordpress-cookie-banner/', label: 'Ratgeber: Cookie-Banner in WordPress einrichten' },
        { href: '/bfsg-check/', label: 'BFSG-Check: Barrierefreiheit prüfen' },
      ]}
    />
  );
}
