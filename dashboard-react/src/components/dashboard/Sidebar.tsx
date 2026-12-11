'use client';

import React, { useState } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { useTheme } from '@/contexts/ThemeContext';
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '@/lib/api-client';
import { useComploaiGuard } from '@/hooks/useComploaiGuard';
import Logo from '@/components/Logo';
import { SiteSwitcher } from '@/components/dashboard/SiteSwitcher';
import {
  LayoutDashboard,
  Cookie,
  Eye,
  Sparkles,
  FileText,
  Building2,
  Settings,
  CreditCard,
  Shield,
  Sun,
  Moon,
  LogOut,
  Menu,
  X,
  Lock,
  ScanLine,
  Globe,
  ListChecks,
  Package,
  BookOpen,
  Radar,
} from 'lucide-react';

interface NavItem {
  label: string;
  icon: React.ElementType;
  href: string;
  // Gated behind the comploai_guard add-on; shown with a lock and routed to the
  // upsell until the add-on is active.
  requiresComploaiGuard?: boolean;
  // Nur im Agentur-/Expert-Tarif nutzbar. Beim Durchlauf als Pro-Kunde standen
  // "Agentur" und "Portfolio-A11y" ungeschuetzt im Menue — Funktionen fuer
  // 299 EUR im Menue eines 49-EUR-Tarifs.
  //
  // Bewusst mit Schloss statt versteckt: was der groessere Tarif kann, soll
  // sichtbar sein. Ein Menuepunkt, der wortlos nichts tut, ist ein Fehler;
  // einer, der zeigt was er kostet, ist ein Angebot.
  requiresAgency?: boolean;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

// Reihenfolge = Arbeitsablauf, nicht Featureliste: erst sehen wo man steht,
// dann pruefen was gilt, dann die Maengel abarbeiten, dann verwalten.
const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Überblick',
    items: [
      { label: 'Dashboard', icon: LayoutDashboard, href: '/' },
    ],
  },
  {
    title: 'Prüfen',
    items: [
      // Der Pflichten-Report klaert zuerst, WELCHE Regeln ueberhaupt gelten —
      // er gehoert vor die Detailscans, nicht dahinter.
      { label: 'Pflichten-Report', icon: Radar, href: '/pflichten-report' },
      { label: 'Cookie-Inventar', icon: ScanLine, href: '/deep-cookie-scanner' },
    ],
  },
  {
    title: 'Umsetzen',
    items: [
      { label: 'Cookies', icon: Cookie, href: '/cookie-compliance' },
      { label: 'Barrierefreiheit', icon: Eye, href: '/accessibility/statement' },
      // Der Kern-Arbeitsschritt des Produkts: Vorschlaege pruefen, freigeben,
      // ausliefern (Widget/Download/PR). Gehoert ins Hauptmenue, nicht ins
      // Avatar-Popover — dort hat ihn niemand gefunden.
      { label: 'Fixes & Freigaben', icon: ListChecks, href: '/accessibility/worklist' },
      { label: 'AI-Compliance', icon: Sparkles, href: '/ai-compliance', requiresComploaiGuard: true },
    ],
  },
  {
    title: 'Verwalten',
    items: [
      { label: 'Einbindung', icon: FileText, href: '/docs/cms' },
      { label: 'Agentur', icon: Building2, href: '/agency', requiresAgency: true },
      // Portfolioweite Barrierefreiheit. Steht bewusst als eigener Punkt und
      // nicht in der Agentur-Uebersicht versteckt: es ist die Arbeit, fuer die
      // der Agentur-Tarif bezahlt wird — zwanzig Websites in einer Liste
      // statt zwanzig Mal die aktive Website wechseln.
      { label: 'Portfolio-A11y', icon: Building2, href: '/agency/barrierefreiheit',
        requiresAgency: true },
    ],
  },
];

// Flache Liste fuer den mobilen Schubladen-Modus und Aktiv-Pruefungen.
const NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

// Secondary destinations — surfaced in the avatar popover and the mobile drawer.
const ACCOUNT_ITEMS: NavItem[] = [
  { label: 'Erste Schritte', icon: BookOpen, href: '/docs/erste-schritte' },
  { label: 'Rechts-Wissen', icon: BookOpen, href: '/knowledge' },
  { label: 'EU-Vergleich', icon: Globe, href: '/compliance/countries' },
  { label: 'Add-ons', icon: Package, href: '/dashboard/addons' },
  { label: 'Einstellungen', icon: Settings, href: '/settings' },
  { label: 'Abo & Rechnung', icon: CreditCard, href: '/subscription' },
];

export const Sidebar: React.FC = () => {
  const router = useRouter();
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { hasComploaiGuard } = useComploaiGuard();
  const [showAccount, setShowAccount] = useState(false);
  const [showMobileMenu, setShowMobileMenu] = useState(false);

  // Tarife, die das Portfolio verwalten duerfen. `expert` ist dabei, weil der
  // Expertenservice mehrere Websites einschliesst — dieselbe Menge wie die
  // Ownership-Pruefung im Backend (website_routes: is_agency).
  const AGENTUR_TARIFE = ['agency', 'expert'];
  const hatAgentur = AGENTUR_TARIFE.includes(user?.plan_type ?? 'free');

  const navTarget = (item: NavItem) => {
    if (item.requiresComploaiGuard && !hasComploaiGuard) return '/ai-compliance/upgrade';
    // Gesperrte Agentur-Punkte fuehren zur Tarifuebersicht statt auf eine
    // Seite, die dann leer bleibt oder mit 403 antwortet.
    if (item.requiresAgency && !hatAgentur) return '/subscription';
    return item.href;
  };
  const isLocked = (item: NavItem) =>
    (!!item.requiresComploaiGuard && !hasComploaiGuard) ||
    (!!item.requiresAgency && !hatAgentur);
  const sperrGrund = (item: NavItem) =>
    item.requiresAgency && !hatAgentur ? 'Im Agentur-Tarif enthalten'
                                       : 'Add-on erforderlich';

  const { data: notifData } = useQuery({
    queryKey: ['notifications-unread-count'],
    queryFn: () => apiClient.get('/api/legal-notifications/stats'),
    staleTime: 60_000,
    retry: false,
  });
  // Offen ist, was weder bestaetigt noch verworfen ist: 'pending' (noch keine
  // Mail) und 'sent'. critical_pending ist eine Teilmenge davon; aufaddiert
  // zaehlte jede kritische Meldung doppelt und jede versendete gar nicht.
  const unreadCount: number =
    ((notifData as any)?.pending ?? 0) + ((notifData as any)?.sent ?? 0);

  const planLabel = (plan?: string) => {
    switch (plan) {
      case 'pro': return 'Pro-Paket';
      case 'agency': return 'Agentur';
      case 'single': return 'Einzelne Säule';
      case 'monitor': return 'Monitoring';
      case 'expert': return 'Expertenservice';
      case 'update': return 'Updateservice';
      default: return 'Kostenlos';
    }
  };
  const activePlanType: string = user?.plan_type ?? 'free';

  const isActive = (href: string) =>
    href === '/' ? pathname === '/' : pathname.startsWith(href);

  const handleLogout = async () => {
    setShowAccount(false);
    await logout();
  };

  const go = (href: string) => {
    router.push(href);
    setShowMobileMenu(false);
  };

  return (
    <>
      {/* Mobile top strip — only the hamburger + logo (lg: hidden) */}
      <div className="rail-mobilebar lg:hidden">
        <button
          onClick={() => go('/')}
          className="flex items-center gap-2"
          aria-label="Zum Dashboard"
        >
          <Logo size="sm" />
        </button>
        <button
          onClick={() => setShowMobileMenu(true)}
          className="p-2 rounded-xl dark:hover:bg-white/5 hover:bg-gray-100 dark:text-zinc-300 text-gray-600"
          aria-label="Menü öffnen"
        >
          <Menu className="w-5 h-5" />
        </button>
      </div>

      {/* Desktop icon rail (lg+) */}
      <nav className="rail hidden lg:flex" role="navigation" aria-label="Hauptnavigation">
        {/* Logo */}
        <button
          onClick={() => go('/')}
          className="rail-logo"
          aria-label="Zum Dashboard"
        >
          <Logo size="sm" />
        </button>

        {/* Primary nav — nach Arbeitsablauf gruppiert */}
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="rail-group" role="group" aria-label={group.title}>
            <p className="rail-grouptitle">{group.title}</p>
            {group.items.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.href);
              const locked = isLocked(item);
              return (
                <button
                  key={item.href}
                  onClick={() => go(navTarget(item))}
                  className={`rail-item${active ? ' active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                >
                  <Icon className="rail-icon" />
                  <span className="rail-label">{item.label}</span>
                  {locked && <Lock className="rail-lock" aria-label={sperrGrund(item)} />}
                </button>
              );
            })}
          </div>
        ))}

        {/* Bottom cluster */}
        <div className="rail-group rail-bottom">
          {/* Agency-only site switcher (renders null for non-agency users) */}
          <div className="rail-siteswitcher">
            <SiteSwitcher />
          </div>

          {/* Einstellungen. Hiess "Benachrichtigungen" mit Glocke, oeffnete aber
              die Einstellungen (12.12.2026). Die Zahl ungelesener Meldungen
              bleibt als Marke am Eintrag. */}
          <button
            onClick={() => router.push('/settings')}
            className="rail-item"
            aria-label={`Einstellungen${unreadCount > 0 ? ` (${unreadCount} ungelesene Benachrichtigungen)` : ''}`}
          >
            <Settings className="rail-icon" />
            <span className="rail-label">Einstellungen</span>
            {unreadCount > 0 && (
              <span
                className="rail-badge"
                style={{ background: 'var(--lime)' }}
              >
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </button>

          {/* Theme toggle */}
          <button
            onClick={toggleTheme}
            className="rail-item"
            aria-label={theme === 'dark' ? 'Helles Theme' : 'Dunkles Theme'}
          >
            {theme === 'dark' ? (
              <Sun className="rail-icon text-amber-400" />
            ) : (
              <Moon className="rail-icon text-zinc-600" />
            )}
            <span className="rail-label">{theme === 'dark' ? 'Helles Theme' : 'Dunkles Theme'}</span>
          </button>

          {/* Avatar + account popover */}
          {user && (
            <div className="relative">
              <button
                onClick={() => setShowAccount(!showAccount)}
                className="rail-avatar-btn"
                aria-label="Konto-Menü"
                aria-expanded={showAccount}
              >
                <div className="relative flex-shrink-0">
                  <div
                    className="w-9 h-9 rounded-full flex items-center justify-center font-bold text-sm text-zinc-950 ring-2 dark:ring-white/10 ring-gray-200"
                    style={{ background: 'var(--lime)' }}
                  >
                    {user.full_name?.charAt(0).toUpperCase() ||
                      user.email?.charAt(0).toUpperCase()}
                  </div>
                  <div className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 bg-green-500 border-2 dark:border-zinc-900 border-white rounded-full" />
                </div>
                <span className="rail-avatar-text">
                  <span className="rail-avatar-name">{user.full_name || user.email}</span>
                  <span className="rail-avatar-plan">{planLabel(activePlanType)}</span>
                </span>
              </button>

              {showAccount && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setShowAccount(false)} />
                  <div className="absolute bottom-0 left-full ml-3 w-56 rounded-2xl shadow-2xl z-20 overflow-hidden border dark:bg-zinc-900 dark:border-zinc-800 bg-white border-gray-200">
                    <div className="px-4 py-3 border-b dark:border-zinc-800 border-gray-100 dark:bg-zinc-900/80 bg-gray-50">
                      <p className="text-sm font-semibold truncate dark:text-white text-gray-900">
                        {user.full_name || user.email}
                      </p>
                      <p className="text-xs mt-0.5 dark:text-zinc-500 text-gray-500">
                        {planLabel(activePlanType)}
                      </p>
                    </div>
                    <div className="py-1.5">
                      {ACCOUNT_ITEMS.map((item) => {
                        const Icon = item.icon;
                        return (
                          <button
                            key={item.href}
                            onClick={() => { router.push(item.href); setShowAccount(false); }}
                            className="w-full px-4 py-2.5 text-left text-sm dark:text-zinc-300 text-gray-700 dark:hover:bg-white/5 hover:bg-gray-50 flex items-center gap-3 transition-colors"
                          >
                            <Icon className="w-4 h-4 dark:text-zinc-500 text-gray-600 dark:text-gray-400" />
                            {item.label}
                          </button>
                        );
                      })}
                    </div>
                    <div className="border-t dark:border-zinc-800 border-gray-100 py-1.5">
                      <button
                        onClick={handleLogout}
                        className="w-full px-4 py-2.5 text-left text-sm text-red-500 dark:hover:bg-red-500/10 hover:bg-red-50 flex items-center gap-3 transition-colors"
                      >
                        <LogOut className="w-4 h-4" />
                        Abmelden
                      </button>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </nav>

      {/* Mobile drawer */}
      {showMobileMenu && (
        <div className="lg:hidden fixed inset-0 z-50">
          <div className="absolute inset-0 bg-black/60" onClick={() => setShowMobileMenu(false)} />
          <div className="absolute top-0 left-0 h-full w-72 max-w-[85vw] dark:bg-zinc-950 bg-white border-r dark:border-white/10 border-gray-200 p-4 overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <span className="font-black text-lg dark:text-white text-gray-900">Menü</span>
              <button
                onClick={() => setShowMobileMenu(false)}
                className="p-2 rounded-xl dark:hover:bg-white/5 hover:bg-gray-100 dark:text-zinc-400 text-gray-500"
                aria-label="Menü schließen"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="mb-4">
              <SiteSwitcher />
            </div>
            <div className="space-y-1">
              {[...NAV_ITEMS, ...ACCOUNT_ITEMS].map((item) => {
                const Icon = item.icon;
                const active = isActive(item.href);
                const locked = isLocked(item);
                return (
                  <button
                    key={item.href}
                    onClick={() => go(navTarget(item))}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold transition-colors ${
                      active
                        ? 'text-zinc-950'
                        : 'dark:text-zinc-300 text-gray-700 dark:hover:bg-white/5 hover:bg-gray-100'
                    }`}
                    style={active ? { background: 'var(--lime)' } : undefined}
                    aria-current={active ? 'page' : undefined}
                  >
                    <Icon className="w-4 h-4" />
                    {item.label}
                    {locked && <Lock className="w-3.5 h-3.5 ml-auto opacity-60" aria-label={sperrGrund(item)} />}
                  </button>
                );
              })}
            </div>
            <div className="border-t dark:border-zinc-800 border-gray-100 mt-4 pt-3">
              <button
                onClick={async () => { setShowMobileMenu(false); await logout(); }}
                className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold text-red-500 dark:hover:bg-red-500/10 hover:bg-red-50 transition-colors"
              >
                <LogOut className="w-4 h-4" />
                Abmelden
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
