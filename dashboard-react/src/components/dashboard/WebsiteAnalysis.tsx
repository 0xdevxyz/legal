'use client';

import React, { useState, useRef, useEffect as useEffectAlias } from 'react';
import { Globe, RefreshCw, AlertTriangle, AlertCircle, CheckCircle, Bot, Download, Eye, Shield, FileText, Cookie, ChevronDown, ListChecks } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { useToast } from '@/components/ui/Toast';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { useQueryClient } from '@tanstack/react-query';
import { useDashboardStore } from '@/stores/dashboard';
import { useStartAIFix, useBookExpert, useComplianceAnalysis, useLatestScan, useActiveFixJobs } from '@/hooks/useCompliance';
import { formatRelativeTime } from '@/lib/utils';
import { SkeletonWebsiteAnalysis } from '@/components/ui/Skeleton';
import { ScoreAnimation, SuccessAnimation } from '@/components/ui/SuccessAnimation';
import type { ComplianceAnalysis, ComplianceIssue } from '@/types/api';
import { darfScanUebernehmen, ersteZurSeite, ergebnisPasstZurSeite, gleicheSeite } from '@/lib/scan-zuordnung';
import { ComplianceIssueCard } from './ComplianceIssueCard';
import { ComplianceIssueGroup } from './ComplianceIssueGroup';
import { ActiveJobsPanel } from './ActiveJobsPanel';
import { useAuth } from '@/contexts/AuthContext';
import { WidgetIntegrationCard } from '@/components/accessibility';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import TCFComplianceWidget from './TCFComplianceWidget';
import { generateSiteId, isScanHash } from '@/lib/siteIdUtils';
import { OptimizationModeLock } from './OptimizationModeLock';
import { ComplianceWizard } from './ComplianceWizard';
import QuickWins from './QuickWins';
import { ManualChecksSection } from './ManualChecksSection';
import { BfsgEinordnungKasten, GepruefteRegeln } from './BfsgEinordnung';
import ScanProgressPanel from './ScanProgressPanel';
import apiClient from '@/lib/api';

export const WebsiteAnalysis: React.FC = () => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const { currentWebsite, analysisData: storedAnalysisData, setAnalysisData, isInOptimizationMode, lockedOptimizationUrl } = useDashboardStore();
  const [expandedPillar, setExpandedPillar] = useState<string | null>(null);
  const [showScoreAnimation, setShowScoreAnimation] = useState(false);
  const [previousScore, setPreviousScore] = useState<number | null>(null);
  const [showWizard, setShowWizard] = useState(false);
  const pillarRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const rawPlanType = user?.plan_type || 'free';
  // Reale Pläne (single/pro/agency/expert/update) auf Fix-Zugriffsstufen abbilden:
  // expert = Done-for-you (Service buchen), jeder andere bezahlte Plan = Self-Service KI-Fixes, sonst free.
  const planType: 'free' | 'paid' | 'expert' =
    rawPlanType === 'expert' ? 'expert'
    : rawPlanType !== 'free' ? 'paid'
    : 'free';

  // Agentur/Expert: jede getrackte Seite ist voll optimierbar → kein Single-Lock.
  const isAgency = rawPlanType === 'agency' || rawPlanType === 'expert';

  const isCurrentSiteLocked = isAgency || (isInOptimizationMode &&
    lockedOptimizationUrl &&
    currentWebsite?.url &&
    (currentWebsite.url === lockedOptimizationUrl ||
     currentWebsite.url.includes(lockedOptimizationUrl) ||
     lockedOptimizationUrl.includes(currentWebsite.url)));

  const isAnalysisOnly = !isAgency && !!(isInOptimizationMode && lockedOptimizationUrl && !isCurrentSiteLocked);
  
  // ✅ PERSISTENCE: Lade letzte Scan-Ergebnisse beim Mount
  const { data: latestScanData, isLoading: isLoadingLatestScan } = useLatestScan();
  const { data: activeJobs = [] } = useActiveFixJobs();
  
  // Fortschritts-Token fuer den Rescan: der Scanner meldet darunter, welche
  // Pruefung gerade laeuft. Ohne ihn sah der Nutzer hier nur "Analysiere…",
  // waehrend derselbe Scan auf der Startseite eine Live-Liste zeigte.
  const scanTokenRef = useRef<string | null>(null);
  // Dasselbe Token als Zustand: das Panel muss neu zeichnen, wenn der
  // entkoppelte Weg die Kennung des Servers nachreicht. Eine Ref allein loest
  // kein Rendern aus, das Panel haette weiter das tote Client-Token gepollt.
  //
  // Der Lauf haengt an der Seite, fuer die er gestartet wurde. Wechselt der
  // Nutzer waehrend der Analyse die Seite, laeuft der Scan serverseitig weiter;
  // das Panel gehoert aber zur alten Seite und darf nicht unter der neuen
  // stehen (dort zeigte es deren Adresse mit dem Fortschritt des fremden Scans).
  const [scanLauf, setScanLauf] = useState<{ url: string; token: string | null } | null>(null);
  const laeuftFuerAktuelleSeite = !!scanLauf && gleicheSeite(scanLauf.url, currentWebsite?.url);
  const istNeuScan = laeuftFuerAktuelleSeite;
  const scanToken = laeuftFuerAktuelleSeite ? scanLauf!.token : null;
  // Die Kennung des Servers gilt nur fuer den Lauf, der sie angefordert hat.
  const uebernehmeKennung = React.useCallback((kennung: string, url: string) => {
    setScanLauf((alt) => (alt && gleicheSeite(alt.url, url) ? { ...alt, token: kennung } : alt));
  }, []);

  // ✅ FIX: Zuerst aus Store lesen, dann ggf. neu laden
  const { data: fetchedAnalysisData, refetch, isLoading } = useComplianceAnalysis(
    currentWebsite?.url || null, // ← CRITICAL FIX: null statt undefined
    scanTokenRef,
    uebernehmeKennung,
  );
  
  // Priorität: DB (latestScan) > Fetched > Store (localStorage-Cache).
  // Bei Agentur NICHT den global letzten Scan bevorzugen — sonst überschreibt er
  // beim Seitenwechsel die per-Domain-Analyse der aktiven Seite.
  //
  // Jede Quelle muss zur gewaehlten Seite passen. `latest-scan` ist der letzte
  // Scan des Kontos, egal welcher Seite, und der Store haelt das, was zuletzt
  // hineingeschrieben wurde: nach einem Seitenwechsel waren das die Issues der
  // alten Seite unter dem Namen der neuen.
  const analysisData: ComplianceAnalysis | null = isAgency
    ? ersteZurSeite([fetchedAnalysisData, storedAnalysisData], currentWebsite?.url)
    : ersteZurSeite([latestScanData, fetchedAnalysisData, storedAnalysisData], currentWebsite?.url);
  
  // ✅ FIX: Gesamter Loading-State berücksichtigt auch latestScan
  const isActuallyLoading = isLoading || (isLoadingLatestScan && !analysisData);
  
  // Wenn neue Daten vom Hook kommen, in Store speichern
  React.useEffect(() => {
    if (fetchedAnalysisData) {
      setAnalysisData(fetchedAnalysisData);
    }
  }, [fetchedAnalysisData, setAnalysisData]);
  
  // ✅ PERSISTENCE: Letzte Scan-Ergebnisse beim Mount in Store laden
  React.useEffect(() => {
    
    if (latestScanData && !storedAnalysisData && !fetchedAnalysisData) {
      // Ist schon eine Seite gewaehlt (Agentur: aktive Seite, sonst nach einem
      // Wechsel), darf der letzte Scan des Kontos sie nicht verdraengen. Er
      // gehoert einer anderen Seite, sobald deren Adresse abweicht.
      const gewaehlt = useDashboardStore.getState().currentWebsite;
      if (gewaehlt && !ergebnisPasstZurSeite(latestScanData, gewaehlt.url)) return;

      // ✅ WICHTIG: Auch die Website-URL im Store setzen, damit der Score angezeigt wird
      const { setCurrentWebsite, updateMetrics } = useDashboardStore.getState();
      // Erst die Seite, dann das Ergebnis: der Store lehnt ein Ergebnis ab, das
      // nicht zur gerade gewaehlten Seite passt.
      setCurrentWebsite({
        id: latestScanData.scan_id || Date.now().toString(),
        url: latestScanData.url,
        name: latestScanData.url,
        lastScan: latestScanData.scan_timestamp || new Date().toISOString(),
        complianceScore: latestScanData.compliance_score || 0,
        status: 'completed' as const
      });
      setAnalysisData(latestScanData);
      
      // Bewusst KEIN updateMetrics: die Kennzahlen-Kacheln zeigen das gesamte
      // Portfolio. Der Score dieses einen Scans steht in currentWebsite (oben
      // gesetzt) und in analysisData; hier hineingeschrieben hat er die
      // Website-Zahl dauerhaft auf 1 genagelt.
    }
  }, [latestScanData, storedAnalysisData, fetchedAnalysisData, setAnalysisData]);
  
  const startAIFix = useStartAIFix();
  const bookExpert = useBookExpert();

  const handleRescan = async () => {
    if (!currentWebsite?.url) {

      return;
    }

    // Die Seite, fuer die DIESER Scan laeuft, jetzt festhalten. Alles unten
    // arbeitet damit und nie mit dem, was beim Fertigwerden gerade gewaehlt ist:
    // der Scan laeuft bis zu mehreren Minuten, und wer waehrenddessen die Seite
    // wechselt, bekam das Ergebnis sonst unter der neuen angezeigt.
    const gescannteUrl = currentWebsite.url;
    const gescannteSeite = currentWebsite;
    const analyseSchluessel = ['compliance-analysis', gescannteUrl];

    // Token VOR der Anfrage erzeugen, damit das Fortschrittspanel vom ersten
    // Moment an pollen kann.
    scanTokenRef.current =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : `scan-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
    setScanLauf({ url: gescannteUrl, token: scanTokenRef.current });

    try {
      // Cache komplett leeren vor dem Rescan
      const { setAnalysisData } = useDashboardStore.getState();
      setAnalysisData(undefined as any);

      // React Query Cache für diese URL invalidieren
      await queryClient.invalidateQueries({ queryKey: analyseSchluessel });
      await queryClient.invalidateQueries({ queryKey: ['latest-scan'] });

      const gestartetUm = Date.now();
      await refetch();

      // NICHT `result.data` von refetch(): das ist der Stand der Abfrage, die der
      // Hook JETZT beobachtet. Wurde die Seite inzwischen gewechselt, ist das die
      // Abfrage der neuen Seite, und ihr Inhalt (oder ihr Fehlen) ist nicht das
      // Ergebnis dieses Scans. Der Scan der alten Seite landet unter ihrem
      // Schluessel im Zwischenspeicher, dort lesen wir ihn.
      const zustand = queryClient.getQueryState<ComplianceAnalysis>(analyseSchluessel);
      const ergebnis =
        zustand && zustand.status === 'success' && zustand.dataUpdatedAt >= gestartetUm
          ? zustand.data
          : undefined;

      if (ergebnis) {
        // Der Scan liegt jetzt in der Historie: Portfolio-Kennzahlen neu holen,
        // gleich fuer welche Seite er lief.
        queryClient.invalidateQueries({ queryKey: ['dashboard-metrics'] });
        queryClient.invalidateQueries({ queryKey: ['latest-scan'] });
        // Schritt "Erste Prüfung" der Einrichtung haengt an diesem Scan.
        queryClient.invalidateQueries({ queryKey: ['einrichtung'] });

        const { setAnalysisData, setCurrentWebsite, currentWebsite: jetzt } = useDashboardStore.getState();

        // Ist der Nutzer weitergezogen, bleibt das Ergebnis an seiner Seite
        // (Zwischenspeicher, Verlauf) und die Anzeige der neuen unberuehrt.
        if (!darfScanUebernehmen(gescannteUrl, jetzt?.url)) {
          return;
        }

        setAnalysisData(ergebnis);

        const newScore = ergebnis.compliance_score || 0;
        const oldScore = gescannteSeite.complianceScore || 0;

        // Der neue Score gehoert an DIESE Seite, nicht in die Portfolio-Kachel.
        setCurrentWebsite({ ...(jetzt ?? gescannteSeite), complianceScore: newScore, lastScan: new Date().toISOString() });

        // ✅ Success-Animation bei Score-Verbesserung
        if (newScore > oldScore && newScore >= 100) {
          setPreviousScore(oldScore);
          setShowScoreAnimation(true);
        }
      }
    } catch (error) {
      console.error('Rescan failed:', error);
    } finally {
      // Nur den eigenen Lauf beenden: lief inzwischen ein Scan einer anderen
      // Seite an, soll dessen Panel stehen bleiben.
      setScanLauf((alt) => (alt && gleicheSeite(alt.url, gescannteUrl) ? null : alt));
    }
  };

  const handleAIFix = (category: string) => {
    if (!analysisData || !analysisData.scan_id) return;

    startAIFix.mutate({ scanId: analysisData.scan_id, categories: [category] });
  };

  const handleBookExpert = (issueId: string) => {

    bookExpert.mutate(issueId);
  };

  const handleNavigateToPillar = (pillarId: string) => {
    setExpandedPillar(pillarId);
    setTimeout(() => {
      const el = pillarRefs.current[pillarId];
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }, 100);
  };

  // ✅ Echte API-Daten verwenden und Issues konvertieren
  const rawIssues = analysisData?.issues || [];
  
  // Konvertiere String-Issues zu strukturierten Objects
  const findings: ComplianceIssue[] = Array.isArray(rawIssues) 
    ? rawIssues.map((issue: any, index: number) => {
        if (typeof issue === 'string') {
          // String-Issue zu Object konvertieren
          const severity = issue.toLowerCase().includes('kritisch') || 
                          issue.toLowerCase().includes('fehlt') ||
                          issue.toLowerCase().includes('nicht gefunden')
            ? 'critical'
            : issue.toLowerCase().includes('empfehlung') 
            ? 'info'
            : 'warning';
          
          // Category aus Text ableiten (✅ MIT BARRIEREFREIHEIT!)
          let category = 'compliance';
          if (issue.includes('Impressum')) category = 'impressum';
          if (issue.includes('Datenschutz')) category = 'datenschutz';
          if (issue.includes('Cookie')) category = 'cookies';
          if (issue.includes('E-Mail')) category = 'contact';
          if (issue.toLowerCase().includes('barrierefreiheit') || 
              issue.toLowerCase().includes('accessibility') ||
              issue.toLowerCase().includes('wcag') ||
              issue.toLowerCase().includes('alt-text') ||
              issue.toLowerCase().includes('kontrast') ||
              issue.toLowerCase().includes('aria')) {
            category = 'barrierefreiheit';
          }
          
          return {
            id: `issue-${index}`,
            category,
            severity,
            title: issue.substring(0, 100),
            description: issue,
            recommendation: 'Bitte korrigieren Sie diesen Punkt',
            legal_basis: severity === 'critical' ? 'DSGVO, DDG, TDDDG' : 'Best Practice',
            auto_fixable: category === 'impressum' || category === 'datenschutz' || category === 'cookies'
          } as ComplianceIssue;
        }
        // Objekt-Issue (von Check-Modulen): id sicherstellen.
        // Manche Check-Module (z. B. Cookie/AGB) liefern keine id mit — ohne id
        // bricht der KI-Fix mit "Ungültige Issue-ID" ab. Fallback wie im Backend:
        // Slug aus Kategorie + Titel.
        const obj = issue as ComplianceIssue;
        if (!obj.id || typeof obj.id !== 'string') {
          const cat = (obj.category || 'compliance').toLowerCase();
          const slug = (obj.title || obj.description || '')
            .toLowerCase()
            .replace(/[^a-z0-9\s]/g, '')
            .split(/\s+/)
            .filter(Boolean)
            .slice(0, 4)
            .join('-');
          obj.id = `${cat}-${slug}`.slice(0, 50) || `issue-${index}`;
        }
        return obj;
      })
    : [];
  
  const complianceScore = analysisData?.compliance_score ?? currentWebsite?.complianceScore ?? 0;

  // 4 Säulen (SSOT v3.0 — identisch zum Backend ScoreCalculator):
  //  - Sicherheit (CSP/HSTS/Header) = DSGVO Art. 32 → fällt in "gdpr"
  //  - Shop-Pflichttexte (Widerruf, Preisangaben) → fallen in "legal"
  const pillars = [
    {
      id: 'accessibility',
      // Beschriftung folgt der BFSG-Einordnung (bfsg_einordnung.py): "(BFSG)",
      // "(WCAG 2.1 AA)" oder "(WCAG 2.1 AA, BFSG-Einordnung offen)". Die
      // Punkte zaehlen in jedem Fall voll; nur die Rechtsfolge wird benannt.
      name: (analysisData as any)?.bfsg_einordnung?.saeulen_beschriftung || 'Barrierefreiheit',
      icon: Eye,
      color: 'blue',
      description: (analysisData as any)?.bfsg_einordnung?.saeulen_beschreibung || 'gemessen gegen WCAG 2.1 AA',
      keywords: ['accessibility', 'wcag', 'aria', 'barrierefreiheit', 'barriere', 'alt-text', 'alt_text', 'kontrast', 'contrast', 'tastat']
    },
    {
      id: 'gdpr',
      name: 'Datenschutz',
      icon: Shield,
      color: 'green',
      description: 'DSGVO inkl. technischer Sicherheit (Art. 32)',
      keywords: ['gdpr', 'dsgvo', 'datenschutz', 'privacy', 'personenbezogen', 'avv',
        'security', 'sicherheit', 'csp', 'content-security', 'hsts', 'x-frame', 'header', 'ssl', 'tls']
    },
    {
      id: 'legal',
      name: 'Pflichttexte',
      icon: FileText,
      color: 'purple',
      description: 'Impressum, AGB, Widerruf, Preisangaben, Shop',
      keywords: ['impressum', 'agb', 'legal', 'rechtlich', 'tmg', 'uwg', 'widerruf',
        'preisangaben', 'preis', 'pangv', 'shop', 'kontakt', 'contact', 'social']
    },
    {
      id: 'cookies',
      name: 'Cookie Compliance',
      icon: Cookie,
      color: 'orange',
      description: 'Cookie-Banner & Consent',
      keywords: ['cookie', 'consent', 'tracking', 'tcf', 'ttdsg']
    }
  ];

  const categorizeIssue = (issue: ComplianceIssue): string => {
    // Reihenfolge der Säulen = Priorität (erste Übereinstimmung gewinnt),
    // damit z.B. "tracking" zuerst Cookies und nicht versehentlich Legal trifft.
    const ordered = ['accessibility', 'cookies', 'gdpr', 'legal'];

    // 1. PRIMÄR: nur über das category-Feld zuordnen — identisch zum Backend
    //    (ScoreCalculator.categorize). So kann ein Wort wie "Inhalt" nicht über den
    //    Teilstring "alt" ein Datenschutz-Issue fälschlich in Barrierefreiheit kippen.
    const cat = (issue.category || '').toLowerCase();
    if (cat) {
      for (const id of ordered) {
        const pillar = pillars.find(p => p.id === id);
        if (pillar && pillar.keywords.some(keyword => cat.includes(keyword))) {
          return pillar.id;
        }
      }
    }

    // 2. FALLBACK (nur für Legacy-String-Issues ohne brauchbares category-Feld):
    //    Titel/Beschreibung heranziehen.
    const text = `${issue.title} ${issue.description}`.toLowerCase();
    for (const id of ordered) {
      const pillar = pillars.find(p => p.id === id);
      if (pillar && pillar.keywords.some(keyword => text.includes(keyword))) {
        return pillar.id;
      }
    }

    return 'legal'; // Default für DDG/UWG-Issues ohne explizites Keyword
  };

  // ✅ NEU: Verwende Backend-Säulen-Scores (wenn vorhanden), sonst Fallback
  const groupedIssues = pillars.map(pillar => {
    const pillarIssues = findings.filter(issue => categorizeIssue(issue) === pillar.id);
    
    // Prüfe ob Backend pillar_scores liefert
    const backendPillarScore = (analysisData as any)?.pillar_scores?.find(
      (p: any) => p.pillar === pillar.id
    );
    
    let score = 100; // Default wenn keine Issues

    if (backendPillarScore) {
      // ✅ BESTE OPTION: Backend-Score verwenden!
      score = backendPillarScore.score;

    } else if (pillarIssues.length > 0) {
      // Fallback: identische Formel wie Backend ScoreCalculator (SSOT v3.0)
      // Säule = max(0, 100 - (critical*25 + warning*8))
      const criticalCount = pillarIssues.filter(i => i.severity === 'critical').length;
      const warningCount = pillarIssues.filter(i => i.severity === 'warning').length;

      score = Math.max(0, 100 - (criticalCount * 25 + warningCount * 8));
    }

    // ✅ v4.0 evidenz-basiert: Status vom Backend übernehmen, sonst aus Score ableiten.
    // 'unverified' = konnte nicht geprüft werden → NIE als grün/bestanden darstellen.
    const criticalCount = pillarIssues.filter(i => i.severity === 'critical').length;
    const status: string =
      backendPillarScore?.status ||
      (criticalCount > 0 ? 'non_compliant' : pillarIssues.length > 0 ? 'partial' : 'compliant');

    return {
      ...pillar,
      issues: pillarIssues,
      score: Math.round(score),
      status,
    };
  });

  // Auto-expand: Säule mit den meisten Critical Issues beim ersten Laden öffnen
  useEffectAlias(() => {
    if (!analysisData || expandedPillar !== null) return;
    const mostCritical = groupedIssues
      .filter(p => p.issues.length > 0)
      .sort((a, b) => {
        const aCrit = a.issues.filter(i => i.severity === 'critical').length;
        const bCrit = b.issues.filter(i => i.severity === 'critical').length;
        if (bCrit !== aCrit) return bCrit - aCrit;
        return b.issues.length - a.issues.length;
      })[0];
    if (mostCritical) {
      setExpandedPillar(mostCritical.id);
    }
  }, [analysisData]);

  useEffectAlias(() => {
    const handler = () => {
      const firstCriticalPillar = groupedIssues.find(p =>
        p.issues.some(i => i.severity === 'critical')
      );
      const targetPillar = firstCriticalPillar || groupedIssues.find(p => p.issues.length > 0);
      if (targetPillar) {
        setExpandedPillar(targetPillar.id);
        setTimeout(() => {
          const el = pillarRefs.current[targetPillar.id];
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 100);
      }
    };
    window.addEventListener('complyo:scroll-to-first-critical', handler);
    return () => window.removeEventListener('complyo:scroll-to-first-critical', handler);
  }, [groupedIssues]);

  useEffectAlias(() => {
    const handler = (e: Event) => {
      const pillarId = (e as CustomEvent).detail?.pillarId;
      if (pillarId) {
        setExpandedPillar(pillarId);
        setTimeout(() => {
          const el = pillarRefs.current[pillarId];
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 100);
      }
    };
    window.addEventListener('complyo:scroll-to-pillar', handler);
    return () => window.removeEventListener('complyo:scroll-to-pillar', handler);
  }, []);

  // Aus einem einzelnen Befund heraus in den gefuehrten Assistenten springen —
  // fuer alles, was sich nicht automatisch beheben laesst.
  useEffectAlias(() => {
    const handler = () => setShowWizard(true);
    window.addEventListener('complyo:open-wizard', handler);
    return () => window.removeEventListener('complyo:open-wizard', handler);
  }, []);

  // Neu-Scan aus dem Orientierungsband heraus anstossen.
  useEffectAlias(() => {
    const handler = () => { void handleRescan(); };
    window.addEventListener('complyo:rescan', handler);
    return () => window.removeEventListener('complyo:rescan', handler);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentWebsite?.url]);

  return (
    <div className="space-y-6">
      {/* ✅ PROMINENTER WEBSITE-BANNER - IMMER SICHTBAR */}
      {currentWebsite && (
        <div className="glass-strong rounded-2xl p-6 border-2 border-[#F59A08]/30 mb-6">
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="flex items-center gap-4 flex-1">
              <div className="p-3 rounded-xl" style={{ background: 'var(--lime-dim)' }}>
                <Globe className="w-8 h-8" style={{ color: 'var(--lime)' }} />
              </div>
              <div className="flex-1">
                <div className="text-xs font-semibold mb-1 uppercase tracking-wider" style={{ color: 'var(--lime)' }}>📊 Analysierte Website</div>
                <div className="text-2xl font-bold text-gray-900 dark:text-white mb-1">{currentWebsite.name || currentWebsite.url}</div>
                <div className="flex items-center gap-3 text-sm text-gray-500 dark:text-zinc-400">
                  <span className="font-mono px-3 py-1 rounded-lg border bg-gray-100 dark:bg-zinc-900/70 border-gray-200 dark:border-zinc-700 text-gray-700 dark:text-zinc-300">{currentWebsite.url}</span>
                  <span className="flex items-center gap-2">
                    <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></span>
                    {formatRelativeTime(currentWebsite.lastScan)}
                  </span>
                </div>
              </div>
            </div>
            
            <div className="flex gap-2 flex-wrap">
              <Button
                variant="secondary"
                size="sm"
                onClick={handleRescan}
                disabled={isActuallyLoading || !currentWebsite.url}
              >
                <RefreshCw className={`mr-2 h-4 w-4 ${isActuallyLoading ? 'animate-spin' : ''}`} />
                {isActuallyLoading ? 'Analysiere...' : 'Neu scannen'}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={async () => {
                  if (analysisData && analysisData.scan_id) {
                    try {
                      const response = await apiClient.get(
                        `/api/v2/reports/${analysisData.scan_id}/download`,
                        { responseType: 'blob' }
                      );
                      const blob = response.data;
                      const url = window.URL.createObjectURL(blob);
                      const a = document.createElement('a');
                      a.href = url;
                      a.download = `complyo-report-${analysisData.scan_id}.pdf`;
                      document.body.appendChild(a);
                      a.click();
                      window.URL.revokeObjectURL(url);
                      document.body.removeChild(a);
                    } catch {
                      showToast('PDF-Download fehlgeschlagen. Bitte versuchen Sie es erneut.', 'error');
                    }
                  }
                }}
                disabled={!analysisData || !analysisData.scan_id}
              >
                <Download className="mr-2 h-4 w-4" />
                PDF
              </Button>
            </div>
          </div>

          {/* Beim Neu-Scan denselben Live-Fortschritt zeigen wie auf der
              Startseite — vorher lief hier nur ein Spinner ohne Auskunft. */}
          {istNeuScan && (
            <div className="mt-5">
              <ScanProgressPanel url={scanLauf!.url} token={scanToken} />
            </div>
          )}
        </div>
      )}

        {/* ✅ NEU: Optimierungsmodus-Übergang */}
      {currentWebsite && analysisData && (
        <ErrorBoundary componentName="OptimizationModeLock">
          <OptimizationModeLock hasInteracted={expandedPillar !== null} />
        </ErrorBoundary>
      )}

    {/* ✅ v4.0: Hinweis bei Platzhalter-/Baustellenseiten + erkanntem Grundsystem */}
    {(analysisData as any)?.scan_notice && (
      <div className="mb-6 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-5">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-6 h-6 text-amber-400 flex-shrink-0 mt-0.5" />
          <div>
            <h4 className="text-base font-bold text-amber-300 mb-1">
              Hinweis zum Scan
              {(analysisData as any)?.detected_cms && (
                <span className="ml-2 text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-200">
                  Grundsystem: {(analysisData as any).detected_cms}
                </span>
              )}
            </h4>
            <p className="text-sm text-amber-100/90 leading-relaxed">
              {(analysisData as any).scan_notice}
            </p>
          </div>
        </div>
      </div>
    )}

    <Card className="mb-8">
        <CardHeader>
          <CardTitle className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl" style={{ background: 'var(--lime-dim)' }}>
              <AlertTriangle className="w-6 h-6" style={{ color: 'var(--lime)' }} />
            </div>
            <span>Compliance-Analyse</span>
            {isInOptimizationMode && lockedOptimizationUrl && (
              <Badge variant="success" className="ml-2">
                Optimierungsmodus
              </Badge>
            )}
            {!isActuallyLoading && findings.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                className="ml-auto gap-2"
                onClick={() => setShowWizard(true)}
              >
                <ListChecks className="w-4 h-4" />
                Schritt-für-Schritt beheben
              </Button>
            )}
          </CardTitle>
        </CardHeader>

        <CardContent>

        {/* ✅ LOADING STATE mit Skeleton Screens */}
        {isActuallyLoading && (
          <SkeletonWebsiteAnalysis />
        )}
        
        {/* ✅ Success-Animationen */}
        {showScoreAnimation && previousScore !== null && (
          <ScoreAnimation
            oldScore={previousScore}
            newScore={complianceScore}
            show={showScoreAnimation}
            onComplete={() => {
              setShowScoreAnimation(false);
              setPreviousScore(null);
            }}
          />
        )}

        {/* ✅ AKTIVE FIX-JOBS */}
        {activeJobs.length > 0 && (
          <div className="mb-6">
            <ActiveJobsPanel jobs={activeJobs} />
          </div>
        )}

        {/* ✅ 4-SÄULEN COMPLIANCE-ANALYSE */}
        {!isActuallyLoading && findings.length > 0 && (
          <div>
            {/* Klartext-Bewertung: ein Satz, der den Score erklaert, bevor die
                Kategorien kommen. Nennt die kritischen Befunde beim Namen und
                zaehlt auch das BESTANDENE — der Nutzer soll sehen, was schon
                in Ordnung ist, nicht nur was fehlt. */}
            <VerdictHeader
              score={complianceScore}
              issues={findings}
              positiveChecks={(analysisData as any)?.positive_checks ?? []}
              detectedCms={(analysisData as any)?.detected_cms}
              pagesScanned={(analysisData as any)?.pages_scanned?.total}
            />

            <div className="flex items-center justify-between mb-6">
              <h3 className="text-xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
                <span className="w-1 h-6 rounded-full" style={{ background: 'var(--lime)' }}></span>
                Compliance-Analyse nach Kategorien
              </h3>
            </div>

            {/* Quick Wins — direkte Navigation zu Säulen */}
            <div className="mb-6">
              <QuickWins issues={findings} onNavigateToPillar={handleNavigateToPillar} />
            </div>
            
            {/* Akkordion-Karten mit Score */}
            <div className="space-y-4">
              {groupedIssues.map((pillar) => {
                const Icon = pillar.icon;
                const issueCount = pillar.issues.length;
                const criticalCount = pillar.issues.filter(i => i.severity === 'critical').length;
                const isExpanded = expandedPillar === pillar.id;
                
                if (!Icon) {
                  return null;
                }
                
                return (
                  <div 
                    key={pillar.id}
                    ref={(el) => { pillarRefs.current[pillar.id] = el; }}
                    className="glass-card rounded-2xl overflow-hidden border dark:border-zinc-800/50 border-gray-200 hover:border-zinc-700/70 transition-all"
                  >
                    {/* Header - Klickbar */}
                    <button
                      onClick={() => setExpandedPillar(isExpanded ? null : pillar.id)}
                      className="w-full p-6 flex items-center justify-between hover:bg-white/[0.02] transition-colors"
                    >
                      <div className="flex items-center gap-4">
                        <div className="p-3 rounded-xl" style={{ background: 'var(--lime-dim)' }}>
                          <Icon className="w-6 h-6" style={{ color: 'var(--lime)' }} />
                        </div>
                        <div className="text-left">
                          <h4 className="text-lg font-bold text-gray-900 dark:text-white flex items-center gap-2 flex-wrap">
                            {pillar.name}
                            {/* ✅ v4.0: evidenz-basierter Status-Badge */}
                            {(() => {
                              const cfg: Record<string, { label: string; cls: string }> = {
                                compliant:     { label: '✓ Keine Befunde', cls: 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30' },
                                partial:       { label: 'Teilweise',      cls: 'bg-amber-500/15 text-amber-400 border border-amber-500/30' },
                                non_compliant: { label: '✗ Befunde offen', cls: 'bg-red-500/15 text-red-400 border border-red-500/30' },
                                unverified:    { label: '? Ungeprüft',    cls: 'bg-zinc-500/15 text-zinc-300 border border-zinc-500/40' },
                              };
                              const s = cfg[(pillar as any).status] || cfg.compliant;
                              return (
                                <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${s.cls}`}>
                                  {s.label}
                                </span>
                              );
                            })()}
                            {issueCount > 0 && (
                              <Badge variant={criticalCount > 0 ? 'critical' : 'warning'}>
                                {issueCount} Issue{issueCount !== 1 ? 's' : ''}
                              </Badge>
                            )}
                          </h4>
                          <p className="text-sm text-gray-600 dark:text-zinc-400 mt-0.5">{pillar.description}</p>
                        </div>
                      </div>
                      
                      <div className="flex items-center gap-4">
                        {/* Score ring (ORION) */}
                        {(() => {
                          const r = 26;
                          const circ = 2 * Math.PI * r;
                          const isUnverified = (pillar as any).status === 'unverified';
                          const pct = Math.max(0, Math.min(100, pillar.score));
                          // Ungeprüft: voller neutraler Ring, kein irreführender 0%-Wert
                          const off = isUnverified ? 0 : circ - (pct / 100) * circ;
                          const ringColor = isUnverified
                            ? '#71717a' // zinc-500
                            : pillar.score >= 80 ? '#F59A08' : pillar.score >= 60 ? '#eab308' : '#ef4444';
                          return (
                            <div className="relative w-[68px] h-[68px] flex-shrink-0">
                              <svg className="w-full h-full -rotate-90" viewBox="0 0 68 68">
                                <circle cx="34" cy="34" r={r} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="6" />
                                <circle
                                  cx="34" cy="34" r={r} fill="none"
                                  stroke={ringColor} strokeWidth="6" strokeLinecap="round"
                                  strokeDasharray={circ} strokeDashoffset={off}
                                  style={{ transition: 'stroke-dashoffset 0.8s ease' }}
                                />
                              </svg>
                              <div className="absolute inset-0 flex flex-col items-center justify-center">
                                {isUnverified ? (
                                  <span className="text-2xl font-black text-gray-700 dark:text-zinc-300 leading-none" title="Konnte nicht geprüft werden">?</span>
                                ) : (
                                  <>
                                    <span className="text-lg font-black text-gray-900 dark:text-white leading-none">{pillar.score}</span>
                                    <span className="text-[9px] text-zinc-500 leading-none mt-0.5">/100</span>
                                  </>
                                )}
                              </div>
                            </div>
                          );
                        })()}

                        {/* Chevron */}
                        <ChevronDown className={`w-5 h-5 text-zinc-400 transition-transform duration-300 ${isExpanded ? 'rotate-180' : ''}`} />
                      </div>
                    </button>

                    {/* Ausklappbare Details */}
                    {isExpanded && issueCount > 0 && (
                      <div className="border-t dark:border-zinc-800/50 border-gray-200 p-6 bg-black/20 animate-slide-down">
                        <div className="space-y-4">
                          {/* BFSG-Einordnung vor den Befunden: erst die Rechtsfolge, dann die Messung */}
                          {pillar.id === 'accessibility' && (
                            <ErrorBoundary componentName="BfsgEinordnungKasten">
                              <BfsgEinordnungKasten einordnung={(analysisData as any)?.bfsg_einordnung} />
                            </ErrorBoundary>
                          )}
                          {/* ✨ NEU: Gruppierte Issues (wenn vorhanden) */}
                          {(() => {
                            const issueGroups = (analysisData as any)?.issue_groups || [];
                            const ungroupedIssues = (analysisData as any)?.ungrouped_issues || [];
                            
                            // 🔍 DEBUG: Log für diese Säule
                            
                            // Filtere Gruppen für diese Säule
                            const pillarGroups = issueGroups.filter((group: any) => 
                              group.category === pillar.id || 
                              (pillar.id === 'gdpr' && group.category === 'datenschutz') ||
                              (pillar.id === 'legal' && group.category === 'impressum')
                            );
                            
                            
                            // Filtere ungrouped Issues für diese Säule
                            const pillarUngrouped = pillar.issues.filter((issue: any) => {
                              // Prüfe ob Issue nicht in einer Gruppe ist
                              const inGroup = issueGroups.some((group: any) => {
                                const groupIssueIds = [
                                  ...(group.sub_issues || []).map((si: any) => si.id),
                                  group.parent_issue?.id
                                ].filter(Boolean);
                                return groupIssueIds.includes(issue.id);
                              });
                              return !inGroup;
                            });
                            
                            return (
                              <>
                                {/* Analyse-Modus Banner pro Säule */}
                                {isAnalysisOnly && (
                                  <div className="flex items-center justify-between gap-3 px-4 py-2.5 mb-4 bg-amber-500/10 border border-amber-500/30 rounded-lg">
                                    <span className="text-xs text-amber-300">
                                      Analyse-Modus — Optimierungen sind nur für <strong className="text-gray-900 dark:text-white">{lockedOptimizationUrl}</strong> verfügbar
                                    </span>
                                    <button
                                      onClick={() => {
                                        if (typeof window !== 'undefined') {
                                          window.dispatchEvent(new CustomEvent('complyo:back-to-optimization'));
                                        }
                                      }}
                                      className="text-xs text-amber-300 hover:text-gray-900 dark:hover:text-white underline whitespace-nowrap"
                                    >
                                      Zurück zur Optimierung
                                    </button>
                                  </div>
                                )}

                                {/* Zeige gruppierte Issues */}
                                {pillarGroups.map((group: any, idx: number) => (
                                  <ErrorBoundary key={`group-${group.group_id}-${idx}`} componentName={`ComplianceIssueGroup (${group.title})`}>
                                    <ComplianceIssueGroup
                                      group={group}
                                      planType={planType}
                                      websiteUrl={analysisData?.url}
                                      scanId={analysisData?.scan_id}
                                      onStartFix={handleAIFix}
                                      isAnalysisOnly={isAnalysisOnly}
                                    />
                                  </ErrorBoundary>
                                ))}
                                
                                {/* Zeige ungrouped Issues */}
                                {pillarUngrouped.map((issue: any, idx: number) => (
                                  <ErrorBoundary key={`eb-${issue.id}-${idx}`} componentName={`ComplianceIssueCard (${issue.title})`}>
                                    <ComplianceIssueCard
                                      key={`${issue.id}-${idx}`}
                                      issue={issue}
                                      planType={planType}
                                      scanId={analysisData?.scan_id}
                                      websiteUrl={analysisData?.url}
                                      onStartFix={handleAIFix}
                                      isAnalysisOnly={isAnalysisOnly}
                                    />
                                  </ErrorBoundary>
                                ))}
                              </>
                            );
                          })()}
                          
                          {/* 🚀 BARRIEREFREIHEIT: Eine einzige, klare Widget-Karte (nicht doppelt!) */}
                          {pillar.id === 'accessibility' && analysisData && (
                            <div className="mt-6 space-y-4">
                              {/* Messprotokoll: geprüfte Regeln ohne Abweichung */}
                              <ErrorBoundary componentName="GepruefteRegeln">
                                <GepruefteRegeln checks={(analysisData as any)?.positive_checks || []} />
                              </ErrorBoundary>
                              {/* ✅ EINZIGE Widget-Integration Card - mit korrektem Status */}
                              <ErrorBoundary componentName="WidgetIntegrationCard">
                                <WidgetIntegrationCard
                                  siteId={(() => {
                                    // ✅ FIX: Generiere Site-ID aus URL statt Scan-Hash zu verwenden
                                    const currentSiteId = analysisData.site_id || analysisData.scan_id || '';
                                    
                                    // Wenn site_id ein Scan-Hash ist, generiere aus URL
                                    if (isScanHash(currentSiteId) || !currentSiteId) {
                                      return generateSiteId(analysisData.url || currentWebsite?.url || '');
                                    }
                                    
                                    return currentSiteId;
                                  })()}
                                  websiteUrl={analysisData.url}
                                  isWidgetActive={analysisData.has_accessibility_widget === true}
                                />
                              </ErrorBoundary>
                            </div>
                          )}
                          
                          {/* 🍪 NEU: Cookie/TCF-Spezifische Komponenten */}
                          {pillar.id === 'cookies' && analysisData && analysisData.tcf_data && (
                            <div className="mt-6">
                              <ErrorBoundary componentName="TCFComplianceWidget">
                                <TCFComplianceWidget
                                  scanId={analysisData.scan_id || analysisData.site_id}
                                  tcfData={analysisData.tcf_data}
                                />
                              </ErrorBoundary>
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                    
                    {/* Leerer Zustand wenn keine Issues */}
                    {isExpanded && issueCount === 0 && (
                      <div className="border-t dark:border-zinc-800/50 border-gray-200 p-6 bg-black/20 space-y-4">
                        {pillar.id === 'accessibility' && (
                          <ErrorBoundary componentName="BfsgEinordnungKasten">
                            <BfsgEinordnungKasten einordnung={(analysisData as any)?.bfsg_einordnung} />
                          </ErrorBoundary>
                        )}
                        <div className="text-center">
                          <CheckCircle className="w-12 h-12 text-green-400 mx-auto mb-3" />
                          <p className="text-gray-700 dark:text-zinc-300 font-medium">Keine Abweichung gefunden</p>
                          {/* Messung, kein Zustand: die Automatik deckt nur einen Teil der Kriterien ab. */}
                          <p className="text-zinc-500 text-sm mt-1">In dieser Kategorie hat die automatische Prüfung keine Abweichung gefunden. Sie deckt nur einen Teil der Anforderungen ab, siehe „Manuell prüfen“.</p>
                        </div>
                        {pillar.id === 'accessibility' && (
                          <ErrorBoundary componentName="GepruefteRegeln">
                            <GepruefteRegeln checks={(analysisData as any)?.positive_checks || []} standardOffen />
                          </ErrorBoundary>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 🧭 Manuell pruefen: Anleitungen fuer nicht-automatisierbare Kriterien */}
        {analysisData && (
          <ErrorBoundary componentName="ManualChecksSection">
            <ManualChecksSection
              checks={(analysisData as any)?.manual_checks || []}
              accessibilityNote={(analysisData as any)?.pillar_notes?.accessibility}
            />
          </ErrorBoundary>
        )}

        {/* ✅ EMPTY STATE - Nur anzeigen wenn wirklich keine Daten */}
        {!currentWebsite && !analysisData && !isActuallyLoading && (
          <div className="text-center py-8">
            <Globe className="mx-auto mb-4 h-12 w-12 text-gray-600 dark:text-gray-400" />
            <p className="text-gray-700 dark:text-gray-300 mb-4">Keine Website analysiert</p>
            <p className="text-gray-600 dark:text-gray-400 text-sm">Geben Sie eine Website-URL ein, um eine Compliance-Analyse zu starten.</p>
          </div>
        )}

        {/* Gewaehlte Seite ohne eigenes Ergebnis: ehrlich leer statt des Standes
            einer anderen Seite. */}
        {currentWebsite && !analysisData && !isActuallyLoading && !istNeuScan && (
          <div className="text-center py-8">
            <Globe className="mx-auto mb-4 h-12 w-12 text-gray-600 dark:text-gray-400" />
            <p className="text-gray-700 dark:text-gray-300 mb-2">
              Für {currentWebsite.name || currentWebsite.url} liegt in dieser Sitzung noch keine Analyse vor.
            </p>
            <p className="text-gray-600 dark:text-gray-400 text-sm">
              {scanLauf && !laeuftFuerAktuelleSeite
                ? `Die Analyse von ${scanLauf.url} läuft weiter; ihr Ergebnis erscheint dort, nicht hier. Mit „Neu scannen“ starten Sie diese Seite.`
                : 'Mit „Neu scannen“ starten Sie die Prüfung dieser Seite.'}
            </p>
          </div>
        )}

        {/* ✅ NO FINDINGS STATE */}
        {currentWebsite && !isActuallyLoading && findings.length === 0 && analysisData && (
          <div className="text-center py-8">
            <CheckCircle className="mx-auto mb-4 h-12 w-12 text-green-400" />
            <p className="text-gray-700 dark:text-gray-300 mb-2">Analyse abgeschlossen</p>
            <p className="text-gray-600 dark:text-gray-400 text-sm">
              {complianceScore >= 80 
                ? 'Ihre Website ist gut konfiguriert!' 
                : 'Es wurden einige Bereiche zur Verbesserung identifiziert.'}
            </p>
          </div>
        )}
      </CardContent>
    </Card>

    {showWizard && (
      <ErrorBoundary componentName="ComplianceWizard">
        <ComplianceWizard
          issues={findings}
          groups={(analysisData as any)?.issue_groups || []}
          planType={planType}
          websiteUrl={analysisData?.url}
          scanId={analysisData?.scan_id}
          onClose={() => setShowWizard(false)}
          onComplete={() => setShowWizard(false)}
        />
      </ErrorBoundary>
    )}
    </div>
  );
};


/** Klartext-Bewertung ueber der Kategorien-Analyse. */
const VerdictHeader: React.FC<{
  score: number;
  issues: Array<{ severity?: string; title?: string }>;
  positiveChecks: Array<unknown>;
  detectedCms?: string | null;
  pagesScanned?: number;
}> = ({ score, issues, positiveChecks, detectedCms, pagesScanned }) => {
  const kritisch = issues.filter((i) => i.severity === 'critical');
  const warnungen = issues.filter((i) => i.severity === 'warning').length;
  const hinweise = issues.filter((i) => i.severity === 'info').length;

  const ueberschrift =
    score >= 90 ? 'Sehr gut aufgestellt.'
    : score >= 70 ? 'Solide Basis — wenige Punkte offen.'
    : score >= 40 ? 'Verbesserungsbedarf erkannt.'
    : 'Dringender Handlungsbedarf.';

  // Die kritischen Befunde beim Namen nennen — der Score allein erklaert nichts.
  const kritischText = kritisch.length > 0
    ? `Kritisch: ${kritisch.slice(0, 2).map((i) => i.title).join(' und ')}${kritisch.length > 2 ? ` — und ${kritisch.length - 2} weitere` : ''}.`
    : 'Keine kritischen Verstöße gefunden.';

  return (
    <div className="mb-6 rounded-2xl border dark:border-zinc-700/50 border-gray-200 dark:bg-zinc-900/60 bg-white p-5">
      <h3 className="text-2xl font-bold dark:text-white text-gray-900 mb-1.5">{ueberschrift}</h3>
      <p className="text-sm dark:text-zinc-400 text-gray-600 leading-relaxed max-w-3xl">
        {kritischText}
        {pagesScanned && pagesScanned > 1 ? ` Geprüft wurden ${pagesScanned} Seiten Ihrer Website.` : ''}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs font-semibold">
        {positiveChecks.length > 0 && (
          <span className="px-2.5 py-1 rounded-full bg-green-500/15 text-green-500 border border-green-500/30">
            ✓ {positiveChecks.length} Regeln geprüft, keine Abweichung
          </span>
        )}
        {kritisch.length > 0 && (
          <span className="px-2.5 py-1 rounded-full bg-red-500/15 text-red-500 border border-red-500/30">
            {kritisch.length} kritisch
          </span>
        )}
        {warnungen > 0 && (
          <span className="px-2.5 py-1 rounded-full bg-amber-500/15 text-amber-500 border border-amber-500/30">
            {warnungen} Warnungen
          </span>
        )}
        {hinweise > 0 && (
          <span className="px-2.5 py-1 rounded-full dark:bg-zinc-700/50 bg-gray-100 dark:text-zinc-400 text-gray-600 border dark:border-zinc-600 border-gray-200">
            {hinweise} Hinweise
          </span>
        )}
        {detectedCms && (
          <span className="px-2.5 py-1 rounded-full bg-blue-500/15 text-blue-500 border border-blue-500/30">
            {detectedCms}
          </span>
        )}
      </div>
    </div>
  );
};
