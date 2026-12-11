'use client';

export const dynamic = 'force-dynamic'
export const fetchCache = 'force-no-store'
export const runtime = 'nodejs'

import { useEffect, useState } from 'react'
import { OnboardingWizard } from '@/components/onboarding/OnboardingWizard'
import { OptimizationQuickNav } from '@/components/dashboard/OptimizationQuickNav'
import { useAuth } from '@/contexts/AuthContext'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { AccessibilityWidget } from '@/components/accessibility/AccessibilityWidget'
import { Orientierungsband } from '@/components/dashboard/Orientierungsband'
import { EinrichtungsKarte } from '@/components/dashboard/EinrichtungsKarte'
import { DashboardRaster } from '@/components/dashboard/anordnen/DashboardRaster'
import { useDashboardMetrics } from '@/hooks/useMetrics'
import { CheckCircle } from 'lucide-react'
import { bezahlterTarifName } from '@/lib/tarifnamen'

export default function Page() {
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [isClient, setIsClient] = useState(false);
  const { user, isLoading } = useAuth();
  const { metrics: apiMetrics } = useDashboardMetrics();

  // Rueckkehr aus dem Kauf: /subscription leitet nach bestaetigter Zahlung mit
  // ?kauf=<tarif> hierher. Angezeigt wird nur ein bekannter Tarifname, danach
  // verschwindet der Parameter aus der Adresszeile (kein zweites Mal beim
  // Neuladen).
  const [kaufTarif, setKaufTarif] = useState<string | null>(null);

  useEffect(() => {
    setIsClient(true);
    const params = new URLSearchParams(window.location.search);
    const kauf = params.get('kauf');
    if (kauf !== null) {
      setKaufTarif(bezahlterTarifName(kauf));
      params.delete('kauf');
      const rest = params.toString();
      window.history.replaceState(null, '', rest ? `/?${rest}` : '/');
    }
  }, []);

  useEffect(() => {
    if (!isClient) return;
    if (isLoading) return;

    if (user?.onboarding_completed) {
      localStorage.setItem('complyo_onboarding_completed', 'true');
      setShowOnboarding(false);
      return;
    }

    const hasCompleted = localStorage.getItem('complyo_onboarding_completed');
    if (!hasCompleted) {
      setShowOnboarding(true);
    } else {
      setShowOnboarding(false);
    }
  }, [user, isLoading, isClient]);

  if (!isClient || isLoading) return null;

  if (showOnboarding) {
    return <OnboardingWizard nachKauf={kaufTarif} onComplete={() => setShowOnboarding(false)} />;
  }

  const scoreTrend = apiMetrics?.scoreTrend ?? null;

  return (
    <ErrorBoundary componentName="Dashboard Page">
        <AccessibilityWidget />
        <OptimizationQuickNav />

        <main role="main" aria-label="Hauptinhalt" className="px-4 sm:px-6 py-6 space-y-6 max-w-[1600px] mx-auto">

          {kaufTarif && (
            <div
              role="status"
              className="flex items-start gap-3 rounded-2xl border border-green-200 dark:border-green-500/30 bg-green-50 dark:bg-green-500/10 px-5 py-4 text-sm text-green-900 dark:text-green-300"
            >
              <CheckCircle className="w-5 h-5 shrink-0 mt-0.5" aria-hidden="true" />
              <p>
                Zahlung bestätigt, Ihr Tarif <strong>{kaufTarif}</strong> ist aktiv.
                Die Einrichtung darunter zeigt den nächsten Schritt.
              </p>
            </div>
          )}

          {/* Orientierung zuerst: wo stehe ich, was ist passiert, was ist der
              nächste Schritt. Steht bei JEDEM Besuch da — nicht nur beim ersten. */}
          <ErrorBoundary componentName="Orientierungsband">
            <Orientierungsband />
          </ErrorBoundary>

          {/* Einrichtung: sechs Schritte, jeder an einer Messung. Zugeklappt,
              sobald alle gemessen erledigt sind. */}
          <ErrorBoundary componentName="Einrichtung">
            <EinrichtungsKarte />
          </ErrorBoundary>

          {/* Alle weiteren Module sind frei anordenbar (zwei Spalten, Ziehen
              oder Pfeile, je Nutzer im Browser gespeichert). Der Katalog steht
              in components/dashboard/anordnen/modulkatalog.tsx. */}
          <DashboardRaster
            userId={user?.id}
            kontext={{ userName: user?.full_name || user?.email, planType: user?.plan_type, scoreTrend }}
          />

        </main>
      </ErrorBoundary>
  );
}
