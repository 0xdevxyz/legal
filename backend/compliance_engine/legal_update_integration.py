"""
Legal Update Integration für Compliance Scanner
Bindet aktuelle Gesetzesänderungen in Scans und Fixes ein
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from .rule_versioning_service import RuleVersioningService

logger = logging.getLogger(__name__)

class LegalUpdateIntegration:
    """
    Integriert aktuelle Gesetzesänderungen in den Compliance-Scanner
    
    ✨ UPGRADED:
    - Automatische wöchentliche Checks
    - User-Notifications bei neuen Updates
    - Smarte Filterung nach Website-Relevanz
    """
    
    def __init__(self, db_pool):
        self.db_pool = db_pool
        self._active_updates = []
        self._last_refresh = None
        self._notification_queue = []
        self._rule_versioning = RuleVersioningService(db_pool)
        
    async def get_active_legal_updates(self, force_refresh: bool = False) -> List[Dict]:
        """
        Holt aktive Gesetzesänderungen aus der Datenbank
        
        Args:
            force_refresh: Erzwingt Aktualisierung des Cache
            
        Returns:
            Liste aktiver Legal Updates
        """
        # Cache für 1 Stunde
        if (not force_refresh and 
            self._last_refresh and 
            (datetime.now() - self._last_refresh).seconds < 3600):
            return self._active_updates
        
        try:
            async with self.db_pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT 
                        id,
                        update_type,
                        title,
                        description,
                        severity,
                        action_required,
                        source,
                        published_at,
                        effective_date,
                        url
                    FROM legal_updates
                    WHERE published_at >= NOW() - INTERVAL '90 days'
                    ORDER BY severity DESC, published_at DESC
                """)
                
                self._active_updates = [dict(row) for row in rows]
                self._last_refresh = datetime.now()
                
                logger.info(f"✅ {len(self._active_updates)} aktive Gesetzesänderungen geladen")
                return self._active_updates
                
        except Exception as e:
            logger.error(f"❌ Fehler beim Laden der Legal Updates: {e}")
            return []
    
    def get_relevant_updates_for_category(
        self, 
        category: str,
        updates: Optional[List[Dict]] = None
    ) -> List[Dict]:
        """
        Filtert Legal Updates nach Compliance-Kategorie
        
        Args:
            category: Compliance-Kategorie (impressum, datenschutz, cookies, barrierefreiheit)
            updates: Optional Liste von Updates (sonst wird Cache verwendet)
            
        Returns:
            Relevante Updates für die Kategorie
        """
        if updates is None:
            updates = self._active_updates
        
        # Mapping von Kategorien zu Update-Types
        category_mapping = {
            'impressum': ['regulation_change', 'new_law'],
            'datenschutz': ['regulation_change', 'court_ruling', 'new_law', 'enforcement'],
            'cookies': ['court_ruling', 'regulation_change', 'enforcement'],
            'barrierefreiheit': ['new_law', 'regulation_change']
        }
        
        relevant_types = category_mapping.get(category.lower(), [])
        
        # Zusätzliche Keyword-Filterung
        keywords = {
            'impressum': ['impressum', 'tmg', 'anbieterkennzeichnung'],
            'datenschutz': ['dsgvo', 'datenschutz', 'privacy', 'gdpr'],
            'cookies': ['cookie', 'tracking', 'consent', 'einwilligung', 'ttdsg'],
            'barrierefreiheit': ['barrierefreiheit', 'accessibility', 'wcag', 'bfsg']
        }
        
        category_keywords = keywords.get(category.lower(), [])
        
        relevant = []
        for update in updates:
            # Filter nach Update-Type
            if update['update_type'] in relevant_types:
                relevant.append(update)
                continue
            
            # Filter nach Keywords in Titel oder Beschreibung
            text = f"{update['title']} {update.get('description', '')}".lower()
            if any(keyword in text for keyword in category_keywords):
                relevant.append(update)
        
        return relevant
    
    def apply_updates_to_scan_results(
        self, 
        scan_results: Dict[str, Any],
        updates: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Haengt jedem Befund die Gesetzes-Updates an, die sein Thema betreffen.

        Mehr nicht. Bis zum 16.09.2026 hat diese Methode auch BEWERTET: jeder
        Befund einer Kategorie stieg eine Stufe, sobald dazu eine kritische
        Aenderung vorlag, und sein Risiko wuchs um die Haelfte. Gemessen an den
        339 aktiven Updates vom 15.09.2026 hatten cookies (141 relevante),
        datenschutz (139) und barrierefreiheit (35) DAUERHAFT ein kritisches
        Update. Die Regel war also keine Verfeinerung, sondern eine
        Dauerverschaerfung: jeder Mangel dieser drei Saeulen zaehlte permanent
        25 statt 8 Punkte, jede Entwarnung wurde zur Warnung. shop und
        ai_act_transparency blieben unberuehrt, weil sie im Woerterbuch der
        Kategorien fehlten. Verschaerft wurde nach Wortliste, nicht nach
        Schwere.

        Ein Urteil aendert nichts an dem, was auf der Seite steht. Was ein
        Befund wiegt, entscheidet der Check, der ihn gemessen hat. Die Aenderung
        steht daneben, als Nachweis und Lesehinweis.
        
        Args:
            scan_results: Scan-Ergebnisse vom Scanner
            updates: Optional Liste von Updates
            
        Returns:
            Angepasste Scan-Ergebnisse
        """
        if updates is None:
            updates = self._active_updates
        
        if not updates:
            return scan_results
        
        # Kategorisiere Issues nach Kategorie
        issues_by_category = {}
        for issue in scan_results.get('issues', []):
            category = issue.get('category', 'other')
            if category not in issues_by_category:
                issues_by_category[category] = []
            issues_by_category[category].append(issue)
        
        # Updates je Kategorie anhaengen
        betroffene = 0
        for category, issues in issues_by_category.items():
            relevant_updates = self.get_relevant_updates_for_category(category, updates)
            if not relevant_updates:
                continue
            nachweis = [
                {
                    'id': u['id'],
                    'title': u['title'],
                    'url': u.get('url')
                }
                for u in relevant_updates[:3]  # Max 3 Updates pro Issue
            ]
            for issue in issues:
                # Auch an einer Entwarnung: "zu diesem Thema hat sich etwas
                # geaendert" ist dort eine Beobachtungsempfehlung.
                issue['relevant_updates'] = nachweis
                betroffene += 1

        # Füge Meta-Info zu Legal Updates hinzu
        scan_results['legal_updates_applied'] = True
        scan_results['active_legal_updates_count'] = len(updates)
        # Befunde mit angehaengtem Update. Vorher zaehlte hier, was
        # hochgestuft wurde, und das Gesamtrisiko stieg deswegen um 30 %.
        scan_results['affected_issues_count'] = betroffene

        return scan_results

    async def get_fix_priority_adjustments(self, updates: Optional[List[Dict]] = None) -> Dict[str, int]:
        """
        Berechnet Prioritäts-Anpassungen für Fixes basierend auf Legal Updates
        
        Returns:
            Dict mit Kategorie -> Prioritäts-Boost
        """
        if updates is None:
            updates = self._active_updates
        
        priority_boost = {}
        
        for category in ['impressum', 'datenschutz', 'cookies', 'barrierefreiheit']:
            relevant = self.get_relevant_updates_for_category(category, updates)
            
            # Kritische Updates geben +100 Priorität
            # High Updates geben +50 Priorität
            boost = 0
            for update in relevant:
                severity = update.get('severity', 'info')
                if severity == 'critical':
                    boost += 100
                elif severity == 'high':
                    boost += 50
                elif severity == 'medium':
                    boost += 25
            
            if boost > 0:
                priority_boost[category] = boost
        
        return priority_boost
    
    async def _is_duplicate_update(self, update_id: Optional[int]) -> bool:
        """
        Lesende Duplikat-Prüfung: existiert ein ÄLTERER legal_updates-Eintrag
        mit gleichem normalisiertem Titel? Dann ist dieser Eintrag ein Duplikat
        und darf keine neue Benachrichtigungswelle auslösen — das Original hat
        seine Notifications bereits erzeugt.

        Fail-open: bei DB-Fehlern wird wie bisher benachrichtigt.
        """
        if not update_id:
            return False
        try:
            async with self.db_pool.acquire() as conn:
                older = await conn.fetchval(
                    """
                    SELECT 1
                    FROM legal_updates lu
                    JOIN legal_updates dup ON dup.id = $1
                    WHERE lu.id < dup.id
                      AND lower(trim(lu.title)) = lower(trim(dup.title))
                    LIMIT 1
                    """,
                    update_id,
                )
            return older is not None
        except Exception as e:
            logger.error(f"_is_duplicate_update({update_id}) failed: {e}")
            return False

    async def create_scan_notification_for_users(
        self,
        update_id: int,
        affected_categories: List[str]
    ) -> int:
        """
        Legt Benachrichtigungen zu einem Rechts-Update an: hoechstens EINE je
        Konto, und nur wenn sich die Rechtsaenderung einer Regel des
        Pflichtenkatalogs zuordnen laesst.

        Stand bis 11.12.2026: je Update eine Zeile je aktiver Website, ohne
        jeden Filter. Gemessen im einzigen Konto mit aktiven Websites (17
        Stueck): 2.331 Zeilen "neu scannen noetig", Glocke 494, davon 488 zu
        laengst archivierten Updates. Ein Sprachmodell erzeugt rund 50 Updates
        im Monat aus Kanzlei-Blogs; die meisten betreffen keinen Betrieb. Eine
        Glocke, die alles meldet, meldet nichts.

        Die Zuordnung nutzt dieselbe deterministische Funktion wie der
        Pflichten-Report (`pflichten_events.map_update_to_rules`), kein
        Sprachmodell. Die Rescan-Markierung der Websites (Schritt 3 der
        Pipeline) bleibt davon unberuehrt.

        Returns:
            Anzahl neu angelegter Benachrichtigungen.
        """
        try:
            from pflichten_events import map_update_to_rules

            async with self.db_pool.acquire() as conn:
                update = await conn.fetchrow(
                    "SELECT title, description, update_type FROM legal_updates WHERE id = $1",
                    update_id,
                )
                if not update:
                    return 0
                regeln = map_update_to_rules(
                    update["title"], update["description"], update["update_type"]
                )
                if not regeln:
                    logger.info(
                        f"Legal Update #{update_id}: keiner Katalogregel zugeordnet, "
                        f"keine Benachrichtigung"
                    )
                    return 0

                # tracked_websites.id ist UUID, scan_history.website_id INTEGER:
                # die Scan-Aktualitaet wird deshalb ueber user_id geprueft.
                konten = await conn.fetch("""
                    SELECT DISTINCT u.id AS user_id
                    FROM users u
                    JOIN tracked_websites tw ON tw.user_id = u.id
                    WHERE tw.status = 'active'
                      AND EXISTS (
                          SELECT 1 FROM scan_history sh
                          WHERE sh.user_id = u.id
                            AND sh.scan_date >= NOW() - INTERVAL '30 days'
                      )
                    ORDER BY u.id
                """)

                angelegt = 0
                for konto in konten:
                    # website_id bleibt NULL (die Meldung gilt dem Konto). Der
                    # UNIQUE-Constraint greift bei NULL nicht, daher NOT EXISTS.
                    ergebnis = await conn.execute("""
                        INSERT INTO user_legal_notifications
                        (user_id, legal_update_id, website_id, notification_type, is_read)
                        SELECT $1, $2, NULL, 'rescan_required', FALSE
                        WHERE NOT EXISTS (
                            SELECT 1 FROM user_legal_notifications
                            WHERE user_id = $1 AND legal_update_id = $2
                        )
                    """, konto['user_id'], update_id)
                    if str(ergebnis).endswith("1"):
                        angelegt += 1

                logger.info(
                    f"Legal Update #{update_id} (Regeln: {', '.join(regeln)}): "
                    f"{angelegt} Konten benachrichtigt"
                )
                return angelegt

        except Exception as e:
            logger.error(f"❌ Fehler bei Benachrichtigungen: {e}")
            return 0

    # ------------------------------------------------------------------
    # NEW: Full pipeline for a single legal_update entry
    # ------------------------------------------------------------------

    async def process_new_legal_update(self, legal_update: Dict) -> Dict:
        """
        Vollständiger Pipeline-Durchlauf für einen neuen Legal-Update-Eintrag:

        1. Betroffene Regeln in compliance_risk_matrix identifizieren
        2. Regeln via RuleVersioningService versionieren
        3. Betroffene tracked_websites als rescan_required markieren
        4. Notification-Queue befüllen (user_legal_notifications)

        Args:
            legal_update: Dict aus der legal_updates Tabelle (muss 'id' enthalten)

        Returns:
            {
                "rules_updated": int,
                "websites_flagged": int,
                "notifications_queued": int
            }
        """
        update_id = legal_update.get("id")
        result = {"rules_updated": 0, "websites_flagged": 0, "notifications_queued": 0}

        try:
            # 1. Betroffene Regeln ermitteln
            affected_rules = await self._rule_versioning.find_rules_affected_by_legal_update(
                legal_update
            )

            # 2. Regel-Versionen erhöhen
            for rule in affected_rules:
                bumped = await self._rule_versioning.bump_rule_version(
                    rule_id=rule["id"],
                    change_description=(
                        f"Aktualisiert durch Legal-Update: {legal_update.get('title', '')}"
                    ),
                    legal_update_id=update_id,
                )
                if bumped:
                    result["rules_updated"] += 1

            # 3. Websites markieren — aber nicht wegen eines Duplikats.
            #
            # Derselbe Guard, den Schritt 4 seit jeher hat. Dass er hier fehlte,
            # war eine Inkonsistenz mit Folgen: ein Titel, den der Feed erneut
            # ausspielt, setzte jede aktive Site wieder auf rescan_required und
            # damit den naechsten Vollscan ueber alle Unterseiten in Gang,
            # obwohl die Rechtslage sich nicht geaendert hatte. Gemessen am
            # 15.09.2026: alle sieben ueberwachten Sites trugen das Kennzeichen
            # dauerhaft, `scan_frequency` war dadurch wirkungslos.
            #
            # Bewusst NICHT geaendert: dass ALLE aktiven Sites markiert werden
            # und nicht nur die "betroffenen". Eine Site ohne Cookie-Banner
            # braucht die Pruefung bei einer Cookie-Entscheidung genauso, sie
            # ist ja moeglicherweise gerade deshalb angreifbar. Eine Auswahl
            # nach Kategorie waere eine Verengung mit Haftungsfolgen und keine
            # Aufraeumarbeit.
            affected_categories = self._extract_affected_categories(legal_update)
            ist_duplikat = bool(update_id) and await self._is_duplicate_update(update_id)
            if ist_duplikat:
                logger.info(
                    f"process_new_legal_update #{update_id}: Duplikat — keine Rescan-Markierung"
                )
                websites_flagged = 0
            elif not self._betrifft_katalogregel(legal_update):
                # Seit 12.12.2026: Ein Update, das keiner Regel des
                # Pflichtenkatalogs zugeordnet ist, aendert nichts an dem, was
                # der Scanner prueft. Gemessen 28.11. bis 11.12.2026: 44 von 85
                # Vollscans liefen wegen "neuer Rechtslage", darunter Meldungen
                # ohne jeden Bezug zu einer Pruefung. Die Auswahl gilt fuer das
                # Update, nicht fuer die Site: trifft eine Regel, werden
                # weiterhin ALLE aktiven Sites markiert (siehe oben).
                logger.info(
                    f"process_new_legal_update #{update_id}: keiner Katalogregel "
                    "zugeordnet, keine Rescan-Markierung"
                )
                websites_flagged = 0
            else:
                websites_flagged = await self._flag_websites_for_rescan(
                    legal_update_id=update_id,
                    reason=legal_update.get("title", "Gesetzliche Änderung erkannt"),
                )
            result["websites_flagged"] = websites_flagged

            # 4. Notifications erstellen — NUR bei Nicht-Duplikat. Duplikate
            #    (gleicher Titel bereits älter in legal_updates) haben ihre
            #    Benachrichtigungswelle schon beim Original ausgelöst; ohne
            #    diesen Guard bekam jeder User dieselbe Meldung zigfach.
            if update_id and affected_categories:
                if ist_duplikat:
                    logger.info(
                        f"process_new_legal_update #{update_id}: Duplikat — keine Notifications"
                    )
                else:
                    angelegt = await self.create_scan_notification_for_users(update_id, affected_categories)
                    result["notifications_queued"] = angelegt if isinstance(angelegt, int) else 0

            logger.info(
                f"process_new_legal_update #{update_id}: "
                f"{result['rules_updated']} rules, "
                f"{result['websites_flagged']} sites, "
                f"{result['notifications_queued']} notifications"
            )
            return result

        except Exception as e:
            logger.error(f"process_new_legal_update failed for #{update_id}: {e}", exc_info=True)
            return result

    def _extract_affected_categories(self, legal_update: Dict) -> List[str]:
        """Ableiten betroffener Kategorien aus update_type + Keywords im Titel."""
        from .rule_versioning_service import CATEGORY_TO_RULE_KEYWORDS

        title_desc = (
            f"{legal_update.get('title', '')} "
            f"{legal_update.get('description', '')} "
            f"{legal_update.get('update_type', '')}"
        ).lower()

        matched = []
        for category, keywords in CATEGORY_TO_RULE_KEYWORDS.items():
            if any(kw in title_desc for kw in keywords):
                matched.append(category)

        return matched or ["datenschutz"]

    @staticmethod
    def _betrifft_katalogregel(legal_update: Dict[str, Any]) -> bool:
        from pflichten_events import map_update_to_rules
        return bool(map_update_to_rules(
            legal_update.get("title") or "",
            legal_update.get("description") or "",
            legal_update.get("update_type") or "",
        ))

    async def _flag_websites_for_rescan(
        self,
        legal_update_id: Optional[int],
        reason: str,
    ) -> int:
        """
        Markiert alle aktiven tracked_websites als rescan_required.

        `affected_categories` war bis zum 15.09.2026 Parameter dieser Methode
        und wurde nie benutzt. Ein Argument, das der Aufrufer ausrechnet und
        die Funktion wegwirft, liest sich wie eine Auswahl, die es nicht gibt:
        markiert werden alle aktiven Sites, und das ist Absicht (Begruendung
        beim Aufrufer). Deshalb raus, statt eine Verengung vorzutaeuschen.

        Returns:
            Anzahl markierter Websites
        """
        try:
            async with self.db_pool.acquire() as conn:
                result = await conn.execute(
                    """
                    UPDATE tracked_websites
                    SET rescan_required        = TRUE,
                        rescan_reason          = $1,
                        rescan_triggered_by    = $2,
                        rescan_flagged_at      = NOW()
                    WHERE status = 'active'
                      AND (rescan_required IS NULL OR rescan_required = FALSE)
                    """,
                    reason,
                    legal_update_id,
                )
                # asyncpg returns e.g. "UPDATE 42"
                count = int(result.split()[-1]) if result else 0
                return count
        except Exception as e:
            logger.error(f"_flag_websites_for_rescan failed: {e}", exc_info=True)
            return 0


# Global instance
legal_update_integration = None


def init_legal_update_integration(db_pool):
    """Initialisiert die Legal Update Integration"""
    global legal_update_integration
    legal_update_integration = LegalUpdateIntegration(db_pool)
    return legal_update_integration

