'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import {
  Globe,
  Users,
  BarChart3,
  TrendingUp,
  CheckCircle,
  AlertCircle,
  RefreshCw,
  Building2,
  CreditCard,
  ArrowRight,
  ExternalLink,
  Plus,
  Loader2,
  Trash2,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import apiClient, { saveTrackedWebsite, deleteTrackedWebsite } from '@/lib/api';
import { useActiveSite } from '@/contexts/ActiveSiteContext';
import { ClientGroup } from '@/components/agency/ClientGroup';
import { AgencyLogoUpload } from '@/components/agency/AgencyLogoUpload';
import { getAgencyClients, type AgencyClient } from '@/lib/agency-api';

interface SiteStat {
  site_id: string;
  url?: string;
  total_impressions: number;
  acceptance_rate: number;
  status?: 'active' | 'inactive' | 'warning';
}

interface AgencyStats {
  sites: SiteStat[];
  totals: {
    total_impressions: number;
    acceptance_rate: number;
    site_count: number;
  };
}

// ─── Skeleton helpers ────────────────────────────────────────────────────────

function SkeletonBox({ className }: { className?: string }) {
  return (
    <div
      className={`animate-pulse dark:bg-zinc-800 bg-gray-100 rounded-lg ${className ?? ''}`}
    />
  );
}

function StatCardSkeleton() {
  return (
    <div className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl p-6">
      <SkeletonBox className="h-4 w-24 mb-3" />
      <SkeletonBox className="h-8 w-16 mb-2" />
      <SkeletonBox className="h-3 w-20" />
    </div>
  );
}

function TableRowSkeleton() {
  return (
    <tr className="border-t dark:border-zinc-800 border-gray-200">
      <td className="px-6 py-4">
        <SkeletonBox className="h-4 w-40" />
      </td>
      <td className="px-6 py-4 text-right">
        <SkeletonBox className="h-4 w-20 ml-auto" />
      </td>
      <td className="px-6 py-4 text-right">
        <SkeletonBox className="h-4 w-14 ml-auto" />
      </td>
      <td className="px-6 py-4 text-right">
        <SkeletonBox className="h-6 w-16 ml-auto rounded-full" />
      </td>
    </tr>
  );
}

// ─── Stat card ────────────────────────────────────────────────────────────────

interface StatCardProps {
  label: string;
  value: string | number;
  sub: string;
  icon: React.ReactNode;
  accent: string; // Tailwind color prefix, e.g. 'blue'
}

function StatCard({ label, value, sub, icon, accent }: StatCardProps) {
  const bg: Record<string, string> = {
    blue: 'bg-blue-500/10 border-blue-500/20',
    green: 'bg-green-500/10 border-green-500/20',
    purple: 'bg-purple-500/10 border-purple-500/20',
    orange: 'bg-teal-500/10 border-teal-500/20',
  };
  const text: Record<string, string> = {
    blue: 'text-blue-400',
    green: 'text-green-400',
    purple: 'text-purple-400',
    orange: 'text-teal-400',
  };
  const iconBg: Record<string, string> = {
    blue: 'bg-blue-500/20',
    green: 'bg-green-500/20',
    purple: 'bg-purple-500/20',
    orange: 'bg-teal-500/20',
  };

  return (
    <div
      className={`border rounded-xl p-6 transition-all duration-200 hover:shadow-lg ${bg[accent] ?? 'dark:bg-zinc-900 bg-white dark:border-zinc-800 border-gray-200'}`}
    >
      <div className="flex items-start justify-between">
        <div>
          <p className={`text-sm font-medium mb-1 ${text[accent] ?? 'dark:text-zinc-400 text-gray-600'}`}>
            {label}
          </p>
          <p className={`text-3xl font-bold ${text[accent] ?? 'dark:text-white text-gray-900'}`}>{value}</p>
          <p className={`text-xs mt-1 opacity-70 ${text[accent] ?? 'dark:text-zinc-500 text-gray-500'}`}>{sub}</p>
        </div>
        <div className={`p-2 rounded-lg ${iconBg[accent] ?? 'dark:bg-zinc-800 bg-gray-100'}`}>{icon}</div>
      </div>
    </div>
  );
}

// ─── Status badge ─────────────────────────────────────────────────────────────

function StatusBadge({ rate }: { rate: number }) {
  if (rate >= 0.6) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-green-500/20 text-green-400 border border-green-500/30">
        <CheckCircle className="w-3 h-3" />
        Aktiv
      </span>
    );
  }
  if (rate >= 0.3) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-teal-500/20 text-teal-400 border border-teal-500/30">
        <AlertCircle className="w-3 h-3" />
        Niedrig
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium dark:bg-zinc-700/50 bg-gray-200 dark:text-zinc-400 text-gray-600 border dark:border-zinc-600/30 border-gray-300">
      <AlertCircle className="w-3 h-3" />
      Inaktiv
    </span>
  );
}

// ─── Projekte (Tracked Websites) ───────────────────────────────────────────────
// Erlaubt es Agenturen, im Agentur-Tab weitere Projekte anzulegen und direkt zum
// Scoring/Optimieren zu springen.

function ProjectsCard() {
  const router = useRouter();
  const { sites, activeSite, setActiveSite, isLoading, refresh } = useActiveSite();
  const [newUrl, setNewUrl] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [deletingId, setDeletingId] = useState<string | number | null>(null);
  // Entfernen in zwei Schritten: der erste Klick fragt nach, erst der zweite
  // loescht. Vorher loeschte ein einzelner Klick auf ein unbeschriftetes
  // Symbol sofort und ohne Rueckfrage.
  const [confirmId, setConfirmId] = useState<string | number | null>(null);
  const [checkoutPlan, setCheckoutPlan] = useState<string | null>(null);

  const PLAN_LIMIT = 25;
  const atLimit = sites.length >= PLAN_LIMIT;

  const startCheckout = async (plan: string) => {
    setCheckoutPlan(plan);
    setError('');
    try {
      const res = await apiClient.post('/api/stripe/create-checkout', {
        plan,
        billing_period: 'monthly',
        success_url: `${window.location.origin}/subscription?success=true&session_id={CHECKOUT_SESSION_ID}`,
        cancel_url: `${window.location.origin}/agency`,
      });
      if (res.data.checkout_url) {
        window.location.href = res.data.checkout_url;
      } else {
        setError(res.data.detail || 'Checkout konnte nicht gestartet werden.');
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Fehler beim Starten des Checkouts.');
    } finally {
      setCheckoutPlan(null);
    }
  };

  const handleAdd = async () => {
    if (!newUrl.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      let url = newUrl.trim();
      if (!/^https?:\/\//i.test(url)) url = 'https://' + url;
      const site = await saveTrackedWebsite(url, 0);
      await refresh();
      setActiveSite(site);
      setNewUrl('');
    } catch (err: any) {
      setError(err?.message ?? 'Projekt konnte nicht angelegt werden.');
    } finally {
      setSaving(false);
    }
  };

  const handleOptimize = (site: (typeof sites)[number]) => {
    setActiveSite(site);
    router.push('/');
  };

  const handleDelete = async (id: string | number) => {
    setDeletingId(id);
    setError('');
    try {
      await deleteTrackedWebsite(id);
      setConfirmId(null);
      await refresh();
    } catch (err: any) {
      setError(err?.message ?? 'Projekt konnte nicht gelöscht werden.');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="mb-8 dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl overflow-hidden">
      <div className="px-6 py-4 border-b dark:border-zinc-800 border-gray-200 flex items-center justify-between">
        <div>
          <h2 className="dark:text-white text-gray-900 font-semibold">Meine Projekte</h2>
          <p className="dark:text-zinc-500 text-gray-500 text-xs mt-0.5">
            Websites anlegen, scannen und optimieren · {sites.length}/{PLAN_LIMIT}
          </p>
        </div>
      </div>

      {/* Add form */}
      <div className="px-6 py-4 border-b dark:border-zinc-800 border-gray-200">
        <div className="flex flex-col sm:flex-row gap-2">
          <label htmlFor="agency-new-project" className="sr-only">Website-URL</label>
          <input
            id="agency-new-project"
            type="url"
            inputMode="url"
            placeholder="https://beispiel.de"
            value={newUrl}
            disabled={atLimit}
            onChange={(e) => setNewUrl(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') handleAdd(); }}
            className="flex-1 px-3 py-2.5 text-sm rounded-lg dark:bg-zinc-800 bg-gray-50 border dark:border-zinc-700 border-gray-200 dark:text-white text-gray-900 placeholder:dark:text-zinc-500 placeholder:text-gray-400 focus:outline-none focus:border-blue-500 disabled:opacity-50"
          />
          <button
            onClick={handleAdd}
            disabled={saving || atLimit || !newUrl.trim()}
            className="flex items-center justify-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-semibold rounded-lg transition-colors duration-200 whitespace-nowrap"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
            Projekt anlegen
          </button>
        </div>
        {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
      </div>

      {/* Upsell: erscheint, sobald das 25-Projekte-Limit erreicht ist */}
      {atLimit && (
        <div className="px-6 py-5 border-b dark:border-zinc-800 border-gray-200 bg-gradient-to-r from-blue-500/5 via-purple-500/5 to-blue-500/5">
          <div className="flex items-start gap-3 mb-4">
            <div className="p-2 bg-blue-500/20 rounded-lg flex-shrink-0">
              <Building2 className="w-5 h-5 text-blue-400" />
            </div>
            <div>
              <h3 className="dark:text-white text-gray-900 font-semibold">
                Limit erreicht – alle {PLAN_LIMIT} Projekte belegt
              </h3>
              <p className="dark:text-zinc-400 text-gray-600 text-sm mt-0.5">
                Erweitere dein Kontingent, um weitere Websites zu ranken und zu optimieren.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {/* Option 1: Einzelplan +1 Seite */}
            <div className="rounded-xl border dark:border-zinc-700 border-gray-200 dark:bg-zinc-900/60 bg-white p-4 flex flex-col">
              <p className="dark:text-white text-gray-900 font-semibold">Einzelplan</p>
              <p className="dark:text-zinc-400 text-gray-600 text-xs mt-0.5 flex-1">
                Eine weitere Website hinzufügen.
              </p>
              <p className="my-3 dark:text-white text-gray-900 font-bold text-2xl">
                29 €<span className="dark:text-zinc-400 text-gray-600 text-sm font-normal">/Monat</span>
              </p>
              <button
                onClick={() => startCheckout('agency_extra')}
                disabled={checkoutPlan !== null}
                className="flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg dark:bg-zinc-800 bg-gray-100 hover:bg-gray-200 dark:hover:bg-zinc-700 dark:text-white text-gray-900 font-semibold text-sm transition-colors disabled:opacity-60"
              >
                {checkoutPlan === 'agency_extra' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
                +1 Website
              </button>
            </div>

            {/* Option 2: Agency Plan 2 +25 Seiten */}
            <div className="relative rounded-xl border border-blue-500/40 bg-gradient-to-br from-blue-500/10 to-purple-500/10 p-4 flex flex-col">
              <span className="absolute -top-2.5 right-3 bg-blue-600 text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
                Bester Wert
              </span>
              <p className="dark:text-white text-gray-900 font-semibold">Agency Plan 2</p>
              <p className="dark:text-zinc-400 text-gray-600 text-xs mt-0.5 flex-1">
                Weitere 25 Websites auf einmal.
              </p>
              <p className="my-3 dark:text-white text-gray-900 font-bold text-2xl">
                299 €<span className="dark:text-zinc-400 text-gray-600 text-sm font-normal">/Monat</span>
              </p>
              <button
                onClick={() => startCheckout('agency2')}
                disabled={checkoutPlan !== null}
                className="flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold text-sm transition-colors disabled:opacity-60"
              >
                {checkoutPlan === 'agency2' ? <Loader2 className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4" />}
                +25 Websites
              </button>
            </div>
          </div>
        </div>
      )}

      {/* List */}
      {isLoading ? (
        <div className="px-6 py-8 flex items-center justify-center dark:text-zinc-500 text-gray-500 text-sm gap-2">
          <Loader2 className="w-4 h-4 animate-spin" /> Projekte werden geladen…
        </div>
      ) : sites.length === 0 ? (
        <div className="px-6 py-8 text-center dark:text-zinc-500 text-gray-500 text-sm">
          Noch keine Projekte. Lege oben deine erste Website an.
        </div>
      ) : (
        <ul className="divide-y dark:divide-zinc-800 divide-gray-200">
          {sites.map((site) => {
            const label = site.url.replace(/^https?:\/\//, '').replace(/\/$/, '');
            const score = site.last_score ?? site.compliance_score ?? null;
            const isActive = activeSite?.id === site.id;
            return (
              <li key={site.id} className="px-6 py-4 flex items-center gap-3 hover:bg-gray-100/30 dark:hover:bg-zinc-800/30 transition-colors duration-150">
                <div className="flex-shrink-0 w-8 h-8 dark:bg-zinc-800 bg-gray-100 rounded-md flex items-center justify-center">
                  <Globe className="w-4 h-4 dark:text-zinc-400 text-gray-600" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="dark:text-white text-gray-900 font-medium truncate">{label}</p>
                  <p className="dark:text-zinc-500 text-gray-500 text-xs">
                    {site.scan_count > 0 ? `${site.scan_count} Scans` : 'Noch nicht gescannt'}
                    {isActive && ' · aktiv'}
                  </p>
                </div>
                {score != null && (
                  <span
                    className={`text-sm font-semibold tabular-nums shrink-0 ${
                      score >= 80 ? 'text-green-400' : score >= 50 ? 'text-teal-400' : 'dark:text-zinc-500 text-gray-500'
                    }`}
                  >
                    {score}%
                  </span>
                )}
                <button
                  onClick={() => handleOptimize(site)}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-blue-600 hover:bg-blue-700 text-white transition-colors shrink-0"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Ranken &amp; optimieren
                </button>
                {confirmId === site.id ? (
                  <span className="flex items-center gap-1.5 shrink-0">
                    <button
                      onClick={() => handleDelete(site.id)}
                      disabled={deletingId === site.id}
                      className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-red-600 hover:bg-red-700 text-white transition-colors disabled:opacity-50"
                    >
                      {deletingId === site.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
                      Wirklich entfernen
                    </button>
                    <button
                      onClick={() => setConfirmId(null)}
                      disabled={deletingId === site.id}
                      className="px-3 py-1.5 text-xs font-medium rounded-lg border dark:border-zinc-700 border-gray-300 dark:text-zinc-300 text-gray-700 hover:bg-gray-100 dark:hover:bg-zinc-800 transition-colors"
                    >
                      Abbrechen
                    </button>
                  </span>
                ) : (
                  <button
                    onClick={() => { setError(''); setConfirmId(site.id); }}
                    aria-label={`${label} entfernen`}
                    className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border dark:border-zinc-700 border-gray-300 dark:text-zinc-300 text-gray-700 hover:text-red-600 hover:border-red-400 hover:bg-red-500/10 transition-colors shrink-0"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Entfernen</span>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function AgencyPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { sites: managedSites } = useActiveSite();
  const [stats, setStats] = useState<AgencyStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [checkoutError, setCheckoutError] = useState('');
  const [clients, setClients] = useState<AgencyClient[]>([]);
  const [clientsLoading, setClientsLoading] = useState(true);
  const [clientsError, setClientsError] = useState<string | null>(null);

  const handleActivateAgency = async () => {
    setCheckoutLoading(true);
    setCheckoutError('');
    try {
      const res = await apiClient.post('/api/stripe/create-checkout', {
        plan: 'agency',
        billing_period: 'monthly',
        success_url: `${window.location.origin}/subscription?success=true&session_id={CHECKOUT_SESSION_ID}`,
        cancel_url: `${window.location.origin}/agency`,
      });
      if (res.data.checkout_url) {
        window.location.href = res.data.checkout_url;
      } else {
        setCheckoutError(res.data.detail || 'Checkout konnte nicht gestartet werden.');
      }
    } catch (err: any) {
      setCheckoutError(err.response?.data?.detail || 'Fehler beim Starten des Checkouts.');
    } finally {
      setCheckoutLoading(false);
    }
  };

  const fetchStats = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<AgencyStats>('/api/cookie-compliance/agency/stats');
      setStats(res.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? err?.message ?? 'Fehler beim Laden der Statistiken.');
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchClients = useCallback(async () => {
    setClientsLoading(true);
    setClientsError(null);
    try {
      const data = await getAgencyClients();
      setClients(data);
    } catch (err: any) {
      setClientsError(err?.response?.data?.detail ?? err?.message ?? 'Fehler beim Laden der Kundengruppen.');
    } finally {
      setClientsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStats();
    fetchClients();
  }, [fetchStats, fetchClients]);

  const isAgency = user?.plan_type === 'agency' || user?.plan_type === 'expert';

  // ─── Upgrade banner (no agency plan) ────────────────────────────────────────
  const UpgradeBanner = () => (
    <div className="mb-8 p-6 bg-gradient-to-r from-blue-500/10 via-purple-500/10 to-blue-500/10 border border-blue-500/30 rounded-xl">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className="p-3 bg-blue-500/20 rounded-xl flex-shrink-0">
            <Building2 className="w-6 h-6 text-blue-400" />
          </div>
          <div>
            <h3 className="dark:text-white text-gray-900 font-semibold text-lg mb-1">Agency Plan erforderlich</h3>
            <p className="dark:text-zinc-400 text-gray-600 text-sm">
              Verwalten Sie mehrere Client-Websites, erhalten Sie aggregierte Consent-Statistiken
              und nutzen Sie White-Label-Funktionen mit dem Agency Plan.
            </p>
            <p className="mt-2 dark:text-white text-gray-900 font-bold text-xl">
              299 €<span className="dark:text-zinc-400 text-gray-600 text-sm font-normal">/Monat</span>
              <span className="ml-3 dark:text-zinc-400 text-gray-600 text-sm font-normal">oder 2.990 €/Jahr</span>
            </p>
            <ul className="mt-3 space-y-1">
              {[
                'Bis zu 25 Client-Websites verwalten',
                'Aggregierte Consent-Statistiken',
                'White-Label Cookie-Banner',
                'Prioritäts-Support',
              ].map((feat) => (
                <li key={feat} className="flex items-center gap-2 text-xs dark:text-zinc-300 text-gray-700">
                  <CheckCircle className="w-3.5 h-3.5 text-blue-400 flex-shrink-0" />
                  {feat}
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="flex flex-col gap-2">
          {checkoutError && (
            <p className="text-red-400 text-sm">{checkoutError}</p>
          )}
          <button
            onClick={handleActivateAgency}
            disabled={checkoutLoading}
            className="flex items-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white font-semibold rounded-lg transition-colors duration-200 whitespace-nowrap flex-shrink-0"
          >
            <CreditCard className="w-4 h-4" />
            {checkoutLoading ? 'Wird gestartet…' : 'Agency Plan aktivieren'}
            {!checkoutLoading && <ArrowRight className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </div>
  );

  // ─── Loading skeleton ────────────────────────────────────────────────────────
  const LoadingSkeleton = () => (
    <div className="px-4 sm:px-6 py-6">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <SkeletonBox className="h-8 w-56 mb-2" />
          <SkeletonBox className="h-4 w-80" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
          {[0, 1, 2, 3].map((i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
        <div className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl overflow-hidden">
          <div className="px-6 py-4 border-b dark:border-zinc-800 border-gray-200">
            <SkeletonBox className="h-5 w-40" />
          </div>
          <table className="w-full">
            <tbody>
              {[0, 1, 2, 3].map((i) => (
                <TableRowSkeleton key={i} />
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );

  // ─── Error state ─────────────────────────────────────────────────────────────
  const ErrorState = () => (
    <div className="px-4 sm:px-6 py-6 min-h-[60vh] flex items-center justify-center">
      <div className="text-center max-w-md">
        <div className="inline-flex items-center justify-center w-16 h-16 bg-red-500/20 rounded-full mb-4">
          <AlertCircle className="w-8 h-8 text-red-400" />
        </div>
        <h2 className="dark:text-white text-gray-900 text-xl font-semibold mb-2">Fehler beim Laden</h2>
        <p className="dark:text-zinc-400 text-gray-600 text-sm mb-6">{error}</p>
        <button
          onClick={fetchStats}
          className="inline-flex items-center gap-2 px-5 py-2.5 dark:bg-zinc-800 bg-gray-100 hover:bg-gray-200 dark:hover:bg-zinc-700 dark:text-white text-gray-900 font-medium rounded-lg transition-colors duration-200"
        >
          <RefreshCw className="w-4 h-4" />
          Erneut versuchen
        </button>
      </div>
    </div>
  );

  // ─── Empty state ─────────────────────────────────────────────────────────────
  const EmptyState = () => (
    <div className="text-center py-16">
      <div className="inline-flex items-center justify-center w-16 h-16 dark:bg-zinc-800 bg-gray-100 rounded-full mb-4">
        <Globe className="w-8 h-8 dark:text-zinc-500 text-gray-500" />
      </div>
      <h3 className="dark:text-white text-gray-900 font-semibold text-lg mb-2">Keine Websites vorhanden</h3>
      <p className="dark:text-zinc-500 text-gray-500 text-sm max-w-sm mx-auto">
        Es wurden noch keine Client-Websites zu Ihrem Agency-Account hinzugefügt.
      </p>
    </div>
  );

  // ─── Render ──────────────────────────────────────────────────────────────────

  if (loading) {
    return <LoadingSkeleton />;
  }

  // ── Paywall: non-agency users see ONLY the upgrade banner ─────────────────
  if (!isAgency) {
    return (
      <main
        role="main"
        aria-label="Agentur-Dashboard"
        className="px-4 sm:px-6 py-6"
      >
        <div className="max-w-7xl mx-auto">
          <div className="mb-8">
            <div className="flex items-center gap-3 mb-1">
              <div className="p-2 bg-blue-500/20 rounded-lg">
                <Building2 className="w-5 h-5 text-blue-400" />
              </div>
              <h1 className="text-2xl font-bold dark:text-white text-gray-900">Agentur-Dashboard</h1>
            </div>
            <p className="dark:text-zinc-400 text-gray-600 text-sm ml-[52px]">
              Verwalten Sie Client-Websites und Consent-Metriken mit dem Agency Plan.
            </p>
          </div>
          <UpgradeBanner />
        </div>
      </main>
    );
  }

  if (error) {
    return <ErrorState />;
  }

  const totalImpressions = stats?.totals?.total_impressions ?? 0;
  const overallRate = stats?.totals?.acceptance_rate ?? 0;
  const sites = stats?.sites ?? [];
  // Gesamte Websites = tatsächlich verwaltete Projekte (nicht nur Sites mit Consent-Daten)
  const totalSites = managedSites.length;
  // Aktive Clients = verwaltete Sites mit mindestens einem Scan
  const activeClients = managedSites.filter((s) => (s.scan_count ?? 0) > 0).length;

  return (
    <main
      role="main"
      aria-label="Agentur-Dashboard"
      className="px-4 sm:px-6 py-6"
    >
        <div className="max-w-7xl mx-auto">
          {/* ── Header ────────────────────────────────────────────────────────── */}
          <div className="mb-8">
            <div className="flex items-center gap-3 mb-1">
              <div className="p-2 bg-blue-500/20 rounded-lg">
                <Building2 className="w-5 h-5 text-blue-400" />
              </div>
              <h1 className="text-2xl font-bold dark:text-white text-gray-900">Agentur-Dashboard</h1>
            </div>
            <p className="dark:text-zinc-400 text-gray-600 text-sm ml-[52px]">
              Übersicht aller verwalteten Client-Websites und aggregierten Consent-Metriken
            </p>
          </div>

          {/* ── Stats grid ────────────────────────────────────────────────────── */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
            <StatCard
              label="Gesamte Websites"
              value={totalSites}
              sub="Alle verwalteten Sites"
              icon={<Globe className="w-5 h-5 text-blue-400" />}
              accent="blue"
            />
            <StatCard
              label="Impressionen gesamt"
              value={totalImpressions.toLocaleString('de-DE')}
              sub="Letzte 30 Tage"
              icon={<BarChart3 className="w-5 h-5 text-purple-400" />}
              accent="purple"
            />
            <StatCard
              label="Akzeptanzrate"
              value={`${(overallRate * 100).toFixed(1)} %`}
              sub="Durchschnitt aller Sites"
              icon={<TrendingUp className="w-5 h-5 text-green-400" />}
              accent="green"
            />
            <StatCard
              label="Aktive Clients"
              value={activeClients}
              sub="Mit Scan-Aktivität"
              icon={<Users className="w-5 h-5 text-teal-400" />}
              accent="orange"
            />
          </div>

          {/* ── Projekte: anlegen / ranken / optimieren (unter den Kennzahlen) ── */}
          <ProjectsCard />

          {/* Agency logo upload (Phase 10 AGENCY-03) */}
          <div className="mb-6">
            <AgencyLogoUpload onUploaded={() => fetchClients()} />
          </div>

          {/* Per-client grouped view (Phase 10 AGENCY-02) */}
          <div className="mb-8">
            <div className="flex items-center justify-between mb-3">
              <h2 className="dark:text-white text-gray-900 font-semibold text-lg">Kunden-Uebersicht</h2>
              {clientsError && (
                <span className="text-red-400 text-xs">{clientsError}</span>
              )}
            </div>
            {clientsLoading ? (
              <div className="space-y-3">
                {[0, 1, 2].map(i => (
                  <div key={i} className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl p-6">
                    <SkeletonBox className="h-5 w-48 mb-2" />
                    <SkeletonBox className="h-3 w-32" />
                  </div>
                ))}
              </div>
            ) : clients.length === 0 ? (
              <div className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl p-8 text-center">
                <p className="dark:text-zinc-400 text-gray-600 text-sm">
                  Noch keine Kunden zugeordnet. Weisen Sie Ihren Sites <code>client_name</code> zu, um sie hier gruppiert zu sehen.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {clients.map(c => (
                  <ClientGroup key={c.client_name} client={c} />
                ))}
              </div>
            )}
          </div>

          {/* ── Client table ──────────────────────────────────────────────────── */}
          <div className="dark:bg-zinc-900 bg-white border dark:border-zinc-800 border-gray-200 rounded-xl overflow-hidden">
            <div className="px-6 py-4 border-b dark:border-zinc-800 border-gray-200 flex items-center justify-between">
              <h2 className="dark:text-white text-gray-900 font-semibold">Client-Websites im Überblick</h2>
              <button
                onClick={fetchStats}
                className="inline-flex items-center gap-1.5 text-xs dark:text-zinc-400 text-gray-600 hover:text-gray-900 dark:hover:text-white transition-colors duration-200"
                aria-label="Statistiken aktualisieren"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Aktualisieren
              </button>
            </div>

            {sites.length === 0 ? (
              <EmptyState />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b dark:border-zinc-800 border-gray-200 text-left">
                      <th className="px-6 py-3 text-xs font-medium dark:text-zinc-400 text-gray-600 uppercase tracking-wider">
                        Website
                      </th>
                      <th className="px-6 py-3 text-xs font-medium dark:text-zinc-400 text-gray-600 uppercase tracking-wider text-right">
                        Impressionen
                      </th>
                      <th className="px-6 py-3 text-xs font-medium dark:text-zinc-400 text-gray-600 uppercase tracking-wider text-right">
                        Akzeptanzrate
                      </th>
                      <th className="px-6 py-3 text-xs font-medium dark:text-zinc-400 text-gray-600 uppercase tracking-wider text-right">
                        Status
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sites.map((site, i) => {
                      const displayUrl = site.url ?? site.site_id.replace(/-/g, '.');
                      return (
                        <tr
                          key={site.site_id}
                          className="border-t dark:border-zinc-800 border-gray-200 hover:bg-gray-100/50 dark:hover:bg-zinc-800/50 transition-colors duration-150"
                        >
                          <td className="px-6 py-4">
                            <div className="flex items-center gap-2">
                              <div className="flex-shrink-0 w-7 h-7 dark:bg-zinc-800 bg-gray-100 rounded-md flex items-center justify-center">
                                <Globe className="w-3.5 h-3.5 dark:text-zinc-400 text-gray-600" />
                              </div>
                              <div>
                                <p className="dark:text-white text-gray-900 font-medium">{displayUrl}</p>
                                {site.url && (
                                  <p className="dark:text-zinc-500 text-gray-500 text-xs font-mono">{site.site_id}</p>
                                )}
                              </div>
                              <a
                                href={`https://${displayUrl}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="ml-1 text-zinc-600 hover:text-zinc-400 transition-colors duration-150"
                                aria-label={`${displayUrl} öffnen`}
                              >
                                <ExternalLink className="w-3.5 h-3.5" />
                              </a>
                            </div>
                          </td>
                          <td className="px-6 py-4 dark:text-zinc-300 text-gray-700 text-right tabular-nums">
                            {site.total_impressions.toLocaleString('de-DE')}
                          </td>
                          <td className="px-6 py-4 dark:text-zinc-300 text-gray-700 text-right tabular-nums">
                            <span
                              className={
                                site.acceptance_rate >= 0.6
                                  ? 'text-green-400'
                                  : site.acceptance_rate >= 0.3
                                  ? 'text-teal-400'
                                  : 'dark:text-zinc-500 text-gray-500'
                              }
                            >
                              {(site.acceptance_rate * 100).toFixed(1)} %
                            </span>
                          </td>
                          <td className="px-6 py-4 text-right">
                            <StatusBadge rate={site.acceptance_rate} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </main>
  );
}
