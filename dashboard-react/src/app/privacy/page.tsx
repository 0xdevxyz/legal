import { redirect } from 'next/navigation';

// Die Datenschutzerklaerung steht an einer Stelle: complyo.de/datenschutz.
// Bis 12.12.2026 lag hier eine zweite Fassung mit Stand November 2025, einem
// Platzhalter statt der Anschrift und einem KI-Anbieter, den complyo nicht
// mehr nutzt. Zwei Fassungen eines Rechtstexts widersprechen sich frueher
// oder spaeter; diese Adresse leitet deshalb nur noch weiter.
export default function PrivacyPage() {
  redirect('https://complyo.de/datenschutz');
}
