#!/usr/bin/env python3
"""
Betriebswächter — meldet stille Ausfälle per Mail, ohne externen Dienst.

Entstanden aus dem Funktions-Audit vom 11.08.2026: Der Banner-Totalausfall
war 10 Stunden unsichtbar (Client-JS, keine Backend-Exception), der
Mail-Demo-Modus wochenlang, die KI-Klassifizierung monatelang. Ein Backend-
Sentry hätte davon wenig gesehen — die Geschäftssignale schon. Genau die
prüft dieser Wächter:

  1. Einwilligungs-Herzschlag: kamen zuletzt Consents rein, wo vorher
     täglich welche kamen? (Der Banner-Crash-Detektor.)
  2. Wirkungs-Herzschlag: melden die Kunden-Widgets noch an /api/wirkung?
  3. Monitor-Puls: hat der Legal-Change-Monitor seinen Tageslauf
     protokolliert? (legal_monitoring_logs, seit 11.08. je Lauf eine Zeile.)
  4. Fehlerdruck & Container-Zustand: liefert der Host-Wrapper mit
     (scripts/betriebswaechter.sh) — docker logs/docker ps sind im
     Container nicht erreichbar.
  5. DSGVO-Hygiene: Löschanträge, die > 7 Tage unbestätigt liegen.
  6. Datensicherung: gibt es einen frischen Abzug, und war er
     wiederherstellbar? Ergänzt am 07.09.2026 — bis dahin gab es weder
     Zeitplan noch Prüfung, und eine stillschweigend gescheiterte Sicherung
     wäre genauso unsichtbar gewesen wie gar keine.
  7. Rechtsquellen: liefern die RSS-Quellen der Rechtsaenderungs-
     Ueberwachung noch? Ergaenzt am 14.09.2026. Bis dahin waren drei der
     13 aktiven Quellen seit ihrer Anlage stumm (EU Parlament: HTTP 202
     als Fehler gebucht; EDPB News und Datenschutz.org: Feed-Adresse
     leitet auf eine HTML-Seite um, HTTP 200 ohne lesbaren Inhalt) —
     und der Lauf meldete jeden Morgen "Feed fetch completed". Die
     Ueberwachung ist ein verkauftes Merkmal: eine stumme Quelle heisst,
     eine Rechtsaenderung wird nicht bemerkt.
  8. Kernrouten: antworten die Endpunkte, die jeder Kunde anfasst?
     Ergänzt am 01.09.2026, weil /api/user/profile und
     /api/legal-ai/archive tagelang 500 warfen und der Wächter
     trotzdem stündlich "alles ruhig" meldete: die Seiten werden zu
     selten aufgerufen, um den Fehlerdruck-Schwellwert zu reißen.
  9. Einbau: traegt jede Site mit freigegebenen Reparaturen auch das
     Widget, das sie ausliefert? Ergaenzt am 18.09.2026, weil
     panoart360.de und osteopathie-limbach.de seit August freigegebene
     Fixes im Manifest fuehrten und keine einzige davon je eine Seite
     erreichte: es war dort nie ein complyo-Skript eingebaut. Pruefung 2
     konnte das nicht sehen: sie vermisst einen Herzschlag, und wer nie
     angefangen hat zu melden, hat keinen.

Alarm nur bei Befund; jeder Befund höchstens einmal je 24 h (State-Datei),
damit ein Dauerzustand nicht stündlich mailt. Läuft als Host-Cron über
`docker run` im Backend-Image (DB + SMTP aus der .env). Logging nur nach
stdout — die Crontab-Zeile leitet host-seitig um (Lehre aus dem
knowledge_updater-Crash).
"""

import asyncio
import json
import logging
import os
import time
import sys

import feedparser
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("betriebswaechter")

DATABASE_URL = os.getenv("DATABASE_URL", "")
EMPFAENGER = os.getenv("COMPLYO_WAECHTER_MAIL", "mail@panoart360.de")
# Telegram ist der Wunsch-Kanal des Betreibers (12.08.); Mail bleibt als
# zweiter Kanal bestehen. Beide fail-open: ein Kanal genügt.
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT = os.getenv("TELEGRAM_CHAT_ID", "")
STATE_PFAD = Path(os.getenv("WAECHTER_STATE_PFAD", "/data/waechter/state.json"))
ERNEUT_NACH_STUNDEN = 24

# Schwellen — bewusst konservativ, damit der Wächter nicht zum Rauschen wird.
CONSENT_MIN_TAGESSCHNITT = 3.0   # erst ab ~3 Consents/Tag ist Stille ein Signal
WIRKUNG_MIN_AKTIVE_SITES = 2     # erst ab 2 meldenden Sites ist Stille ein Signal
FEHLERDRUCK_JE_STUNDE = 20       # ERROR-Zeilen/h im Backend-Log
MONITOR_MAX_ALTER_STUNDEN = 26   # Tageslauf 05:00 + Puffer
SICHERUNG_MAX_ALTER_STUNDEN = 30  # Tageslauf 02:30 + Puffer
SICHERUNG_MARKE = Path(os.getenv("WAECHTER_SICHERUNG_MARKE",
                                 "/data/waechter/datensicherung.json"))

# Einbau-Pruefung: traegt jede Site mit freigegebenen Reparaturen auch das
# Widget, ueber das sie ausgeliefert werden? Einmal taeglich, weil sich der
# Einbau einer Seite nicht im Stundentakt aendert.
WIDGET_ADRESSE = os.getenv("WAECHTER_WIDGET_ADRESSE",
                           "api.complyo.de/api/widgets/accessibility.js")
EINBAU_PRUEFSTUNDE = int(os.getenv("WAECHTER_EINBAU_STUNDE", "6"))
EINBAU_ZEITLIMIT = 25
EINBAU_KENNUNG = "complyo-Einbauwaechter/1.0 (+https://complyo.de)"
# Zeichen hinter einem data-site-id, in denen die Kennung stehen darf.
# Grosszuegig, weil Maskierungen die Zeichenkette verlaengern.
KENNUNG_NAEHE = 40

# Rechtsquellen. Eine Quelle gilt erst nach 30 Tagen ohne Eintrag als
# verdaechtig — Behoerdenfeeds veroeffentlichen wirklich selten. Erst dann
# wird sie live nachgemessen, damit der Waechter nicht stuendlich 13 fremde
# Server abklappert.
QUELLEN_LEER_TAGE = int(os.getenv("WAECHTER_QUELLEN_LEER_TAGE", "30"))
# Wenn ueberhaupt keine Quelle mehr etwas liefert, ist die ganze Saeule tot.
QUELLEN_STILLE_TAGE = int(os.getenv("WAECHTER_QUELLEN_STILLE_TAGE", "7"))

# Kernrouten, stellvertretend für die vier Säulen plus Konto und Bezahlung.
# Bewusst kurz: der Wächter soll Ausfälle melden, nicht die API testen.
ROUTEN_BASIS = os.getenv("WAECHTER_API_BASIS", "http://complyo-backend:8002")
ROUTEN_OEFFENTLICH = [
    "/api/health",
    "/api/stripe/plans",
    "/api/knowledge/search?q=impressum",
    "/api/widgets/accessibility.js",
    "/api/widgets/cookie-compliance.js",
]
ROUTEN_ANGEMELDET = [
    "/api/user/profile",
    "/api/v2/dashboard/metrics",
    "/api/legal-ai/archive",
    "/api/cookie-compliance/my-config",
    "/api/accessibility/agency/worklist",
]
# Aussenwaechter (Nachtschicht 01.12.2026): dieselben Routen OHNE Anmeldung, und zwar
# ueber den oeffentlichen Weg (nginx), wie ein Fremder sie sieht. Jede Antwort ausser
# 401/403 ist ein Befund. Anlass: GET /api/v2/dashboard/stats?user_id=N lieferte seit
# 11/2025 die Scans jedes Kontos, kein Waechter fragte je ohne Anmeldung nach.
AUSSEN_BASIS = os.getenv("WAECHTER_AUSSEN_BASIS", "https://api.complyo.de")
ROUTEN_NUR_ANGEMELDET = ROUTEN_ANGEMELDET + [
    "/api/v2/dashboard/stats?user_id=1",
    "/api/v2/dashboard/stats?user_id=5",
]


async def pruefe_aussen_ohne_anmeldung() -> list:
    try:
        import aiohttp
    except Exception as e:
        return [("aussen-unpruefbar", f"Aussenwaechter nicht moeglich: {e}")]
    offen = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=ROUTEN_ZEITLIMIT)) as sitzung:
        for pfad in ROUTEN_NUR_ANGEMELDET:
            try:
                async with sitzung.get(AUSSEN_BASIS + pfad, allow_redirects=False) as antwort:
                    if antwort.status not in (401, 403):
                        offen.append(f"{pfad} → {antwort.status}")
            except Exception:
                continue  # Netz weg meldet pruefe_kernrouten
    if offen:
        return [("aussen-ohne-anmeldung-" + ";".join(sorted(o.split(" ")[0] for o in offen)),
                 "Ohne Anmeldung erreichbar (erwartet 401/403): " + "; ".join(offen))]
    return []


# Konto, in dessen Namen die angemeldeten Routen geprüft werden.
WAECHTER_KONTO_ID = int(os.getenv("WAECHTER_KONTO_ID", "5"))
ROUTEN_ZEITLIMIT = 25


def bewerte_herzschlag(vergleich_pro_tag: float, aktuell_24h: int,
                       mindest_schnitt: float) -> bool:
    """True = Alarm: vorher regelmäßig Signale, jetzt komplette Stille."""
    return vergleich_pro_tag >= mindest_schnitt and aktuell_24h == 0


UPDATE_STILLE_TAGE = 7
UPDATE_STILLE_MIN_NEWS = 20


def bewerte_update_stille(letztes_update, frische_news: int, jetzt=None):
    """Meldungen kommen an, aber seit einer Woche wird keine mehr zu einem
    Rechts-Update. Ohne frische Meldungen bleibt die Pruefung still: dann
    liegt es an den Quellen, und das meldet `pruefe_rechtsquellen`."""
    if letztes_update is None or frische_news < UPDATE_STILLE_MIN_NEWS:
        return None
    jetzt = jetzt or datetime.now(letztes_update.tzinfo)
    tage = (jetzt - letztes_update).total_seconds() / 86400
    if tage <= UPDATE_STILLE_TAGE:
        return None
    return (
        "rechts-updates-stille",
        f"Seit {tage:.0f} Tagen kein neues Rechts-Update, obwohl die Quellen in "
        f"7 Tagen {frische_news} Meldungen geliefert haben. So sah der Ausfall "
        f"vom 01.12.2026 aus (Sprachmodell lehnte jeden Aufruf ab). "
        f"Log /var/log/complyo-legal-monitor.log und Modellnamen in ki_zugang.py pruefen.",
    )


KI_PROBE_STUNDE_UTC = 3


async def pruefe_ki_modelle(stunde=None) -> list:
    """Antworten die Modelle, an denen verkaufte Funktionen haengen?

    Einmal am Tag je ein Kurzaufruf (5 Token) an das Text- und das
    Schnellmodell. Ein Modell, das der Anbieter nicht mehr liefert, faellt so
    am selben Tag auf und nicht erst, wenn ein Kunde einen Rechtstext
    erzeugen will. `ki_zugang.chat` wuerde auf das naechste Modell der Kette
    ausweichen; die Probe ruft deshalb `_chat_einmal`, sie will den Zustand
    des eingetragenen Modells sehen, nicht den des Ersatzes.
    """
    stunde = datetime.now(timezone.utc).hour if stunde is None else stunde
    if stunde != KI_PROBE_STUNDE_UTC:
        return []
    import ki_zugang
    from compliance_engine import ai_budget

    befunde = []
    with ai_budget.konto_setzen(ai_budget.SYSTEM):
        for rolle, modell in (("Textmodell", ki_zugang.MODELL_TEXT),
                              ("Schnellmodell", ki_zugang.MODELL_SCHNELL)):
            try:
                antwort = await ki_zugang._chat_einmal(
                    model=modell, messages=[{"role": "user", "content": "ok"}],
                    zweck="Waechter Modellprobe", max_tokens=5, timeout=30,
                )
            except ki_zugang.BudgetErschoepft:
                # Kein Modellausfall, aber die Probe hat nichts gesehen. Das
                # muss dastehen, sonst ist eine blinde Probe eine gruene Probe.
                befunde.append((
                    "ki-probe-ohne-budget",
                    "Die taegliche Probe der KI-Modelle konnte nicht laufen: das "
                    "KI-Budget des Systemkontos laesst keinen Aufruf zu (Redis "
                    "nicht erreichbar oder Tagesbudget aufgebraucht).",
                ))
                break
            if not antwort.erfolg and antwort.modell_fehlt:
                befunde.append((
                    f"ki-modell-fehlt:{modell}",
                    f"{rolle} {modell} wird vom Anbieter nicht mehr geliefert "
                    f"({(antwort.fehler or '')[:120]}). Rechtstexte und Rechts-Monitor "
                    f"laufen auf dem Ersatzmodell der Kette. Namen in backend/ki_zugang.py anpassen.",
                ))
    return befunde


def lade_state() -> dict:
    try:
        return json.loads(STATE_PFAD.read_text())
    except Exception:
        return {}


def speichere_state(state: dict) -> None:
    try:
        STATE_PFAD.parent.mkdir(parents=True, exist_ok=True)
        STATE_PFAD.write_text(json.dumps(state, indent=1))
    except OSError as e:
        # Ohne State mailt der Wächter schlimmstenfalls stündlich — das ist
        # besser als gar nicht, deshalb kein Abbruch.
        logger.warning(f"State nicht schreibbar ({STATE_PFAD}): {e}")


def dedupliziere(befunde: list, state: dict, jetzt: datetime) -> list:
    """Nur Befunde durchlassen, die nicht binnen 24 h schon gemeldet wurden."""
    frisch = []
    for schluessel, text in befunde:
        letzter = state.get(schluessel)
        if letzter:
            try:
                if jetzt - datetime.fromisoformat(letzter) < timedelta(hours=ERNEUT_NACH_STUNDEN):
                    logger.info(f"unterdrückt (schon gemeldet): {schluessel}")
                    continue
            except ValueError:
                pass
        frisch.append((schluessel, text))
        state[schluessel] = jetzt.isoformat()
    return frisch


async def pruefe_datenbank() -> list:
    """Alle DB-gestützten Checks. Liefert [(schluessel, text), ...]."""
    import asyncpg

    befunde = []
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        # 1) Einwilligungs-Herzschlag
        vergleich = await conn.fetchval(
            "SELECT count(*)/7.0 FROM cookie_consent_logs "
            "WHERE timestamp >= NOW() - INTERVAL '8 days' "
            "AND timestamp < NOW() - INTERVAL '1 day'"
        ) or 0
        aktuell = await conn.fetchval(
            "SELECT count(*) FROM cookie_consent_logs "
            "WHERE timestamp >= NOW() - INTERVAL '1 day'"
        ) or 0
        if bewerte_herzschlag(float(vergleich), int(aktuell), CONSENT_MIN_TAGESSCHNITT):
            befunde.append((
                "consent-stille",
                f"Keine einzige Cookie-Einwilligung in 24 h (Vorwoche: "
                f"{float(vergleich):.1f}/Tag). So sah der Banner-Totalausfall "
                f"vom 10.08. aus — Banner auf einer Kundenseite prüfen.",
            ))

        # 2) Wirkungs-Herzschlag der Accessibility-Widgets
        aktive = await conn.fetchval(
            "SELECT count(DISTINCT site_id) FROM accessibility_wirkung "
            "WHERE zuletzt >= NOW() - INTERVAL '7 days'"
        ) or 0
        frische = await conn.fetchval(
            "SELECT count(DISTINCT site_id) FROM accessibility_wirkung "
            "WHERE zuletzt >= NOW() - INTERVAL '1 day'"
        ) or 0
        if aktive >= WIRKUNG_MIN_AKTIVE_SITES and frische == 0:
            befunde.append((
                "wirkung-stille",
                f"Kein Widget meldet mehr Wirkung (/api/wirkung): 0 von "
                f"{aktive} zuletzt aktiven Sites in 24 h. Auslieferung von "
                f"accessibility.js prüfen.",
            ))

        # 3) Monitor-Puls (Tabelle wird seit 11.08. je Lauf beschrieben;
        #    solange sie leer ist, greift der Check bewusst noch nicht)
        letzter_lauf = await conn.fetchval(
            "SELECT MAX(scan_date) FROM legal_monitoring_logs WHERE status = 'completed'"
        )
        hat_laeufe = await conn.fetchval("SELECT count(*) FROM legal_monitoring_logs") or 0
        if hat_laeufe and letzter_lauf:
            alter = datetime.now(letzter_lauf.tzinfo) - letzter_lauf
            if alter > timedelta(hours=MONITOR_MAX_ALTER_STUNDEN):
                befunde.append((
                    "monitor-puls",
                    f"Legal-Change-Monitor: letzter erfolgreicher Lauf vor "
                    f"{alter.total_seconds() / 3600:.0f} h (Soll: täglich 05:00). "
                    f"Cron-Log /var/log/complyo-legal-monitor.log prüfen.",
                ))

        # 3b) Kommt beim Monitor auch etwas heraus? Der Puls oben sieht nur,
        #     ob ein Lauf 'completed' schrieb. Vom 01.12. bis 11.12.2026 schrieb
        #     er das jeden Tag, waehrend das Sprachmodell jeden Aufruf mit 404
        #     ablehnte: elf Laeufe, null Rechts-Updates. Das Signal ist deshalb
        #     das Ergebnis: Quellen liefern Meldungen, aber es entsteht kein
        #     einziges Update mehr.
        letztes_update = await conn.fetchval("SELECT MAX(created_at) FROM legal_updates")
        frische_news = await conn.fetchval(
            "SELECT count(*) FROM legal_news "
            "WHERE COALESCE(fetched_date, created_at) >= NOW() - INTERVAL '7 days'"
        ) or 0
        stille = bewerte_update_stille(letztes_update, int(frische_news))
        if stille:
            befunde.append(stille)

        # 4) DSGVO-Hygiene: liegengebliebene Löschanträge
        liegend = await conn.fetchval(
            "SELECT count(*) FROM gdpr_deletion_requests "
            "WHERE status = 'pending' AND requested_at < NOW() - INTERVAL '7 days'"
        ) or 0
        if liegend:
            befunde.append((
                "gdpr-antraege",
                f"{liegend} DSGVO-Löschantrag/-anträge seit > 7 Tagen unbestätigt "
                f"(Art. 12: unverzüglich, spätestens ein Monat). "
                f"POST /api/gdpr/admin/confirm-deletion.",
            ))
    finally:
        await conn.close()
    return befunde


def bewerte_quelle(name: str, eintraege_gesamt: int, status: int,
                   eintraege_im_feed: int, fehler: str) -> tuple:
    """Eine Quelle einordnen, die seit QUELLEN_LEER_TAGE nichts geliefert hat.

    Reine Entscheidung, damit sie ohne Netz und ohne DB pruefbar ist.
    Rueckgabe: (schluessel, text) oder None (= kein Befund).

    Die Unterscheidung, auf die es ankommt: eine Quelle, die einen lesbaren
    Feed liefert und nur selten veroeffentlicht (BayLDA: 20 Eintraege, der
    neueste von Maerz), ist gesund. Eine Quelle, die HTTP 200 und nichts
    Lesbares liefert, ist kaputt — sieht aber im Log genauso aus. Wer beide
    gleich behandelt, baut entweder eine Fehlalarm-Maschine oder einen
    Waechter, der den echten Ausfall verschweigt.
    """
    stelle = f"rss_feed_sources: {name}"
    fehler = fehler.rstrip().rstrip(".")
    if fehler:
        return (f"quelle-abruf:{name}",
                f"Rechtsquelle „{name}“ nicht abrufbar: {fehler}. "
                f"Seit {QUELLEN_LEER_TAGE} Tagen kein Eintrag. {stelle}")
    if status in (204, 304):
        # Gueltige Antwort ohne Inhalt. Kein Ausfall.
        return None
    if status >= 400:
        return (f"quelle-abruf:{name}",
                f"Rechtsquelle „{name}“ antwortet mit HTTP {status}. "
                f"Seit {QUELLEN_LEER_TAGE} Tagen kein Eintrag. {stelle}")
    if eintraege_im_feed == 0:
        return (f"quelle-leer:{name}",
                f"Rechtsquelle „{name}“ antwortet mit HTTP {status}, liefert "
                f"aber keinen lesbaren Feed (0 Eintraege). Typisch fuer eine "
                f"Feed-Adresse, die inzwischen auf eine HTML-Seite umleitet. "
                f"{stelle}")
    if eintraege_gesamt == 0:
        return (f"quelle-ohne-treffer:{name}",
                f"Rechtsquelle „{name}“ liefert {eintraege_im_feed} Eintraege, "
                f"aber seit ihrer Anlage wurde kein einziger gespeichert. "
                f"Stichwortfilter (keywords) oder Speicherung pruefen. {stelle}")
    # Feed lebt und hat schon geliefert — veroeffentlicht nur gerade nichts.
    return None


async def pruefe_rechtsquellen() -> list:
    """Liefern die RSS-Quellen der Rechtsaenderungs-Ueberwachung noch?

    Gemessen wird die Zieltabelle `legal_news`, nicht der Rueckgabewert des
    Abrufs. Der sagte am 14.09.2026 elf Morgen in Folge "11 Feeds
    verarbeitet", waehrend drei Quellen nie einen Eintrag erzeugt hatten.

    Nur Quellen, die in der Tabelle auffaellig sind, werden live nachgemessen
    — und zwar mit demselben Abruf, den der Dienst benutzt (NewsService.
    _abrufen). Ein Waechter, der anders abruft als das Produkt, bewacht
    seinen eigenen Code.
    """
    import asyncpg
    from news_service import NewsService

    befunde = []
    abruf = NewsService(None)  # _abrufen braucht den Pool nicht
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        aktive = await conn.fetch(
            f"""
            SELECT s.name, s.url,
                   (SELECT count(*) FROM legal_news n WHERE n.source = s.name)
                       AS gesamt,
                   (SELECT count(*) FROM legal_news n WHERE n.source = s.name
                        AND n.fetched_date >= NOW() - INTERVAL '{QUELLEN_LEER_TAGE} days')
                       AS frisch
            FROM rss_feed_sources s
            WHERE s.is_active = TRUE
            ORDER BY s.id
            """
        )
        if not aktive:
            return [("quellen-keine-aktive",
                     "Keine einzige aktive Rechtsquelle konfiguriert. Die "
                     "Rechtsaenderungs-Ueberwachung laeuft ins Leere.")]

        # 1) Saeulen-Puls: kommt ueberhaupt noch etwas herein?
        juengster = await conn.fetchval("SELECT MAX(fetched_date) FROM legal_news")
        if juengster:
            alter = datetime.now() - juengster
            if alter > timedelta(days=QUELLEN_STILLE_TAGE):
                befunde.append((
                    "quellen-stille",
                    f"Seit {alter.days} Tagen kein einziger neuer Rechts-Eintrag "
                    f"aus {len(aktive)} aktiven Quellen (Soll: taeglich 06:00, "
                    f"cronjobs/fetch_news.py). /var/log/complyo-news-fetch.log.",
                ))

        # 2) Die still gebliebenen Quellen einzeln nachmessen.
        stumm = [q for q in aktive if q["frisch"] == 0]
        for q in stumm:
            status, eintraege, fehler = 0, 0, ""
            try:
                response, fehler = await abruf._abrufen(q["url"], q["name"])
                if response is not None:
                    status = response.status_code
                    if status < 400 and status not in (204, 304):
                        gelesen = feedparser.parse(response.text)
                        eintraege = len(gelesen.entries)
            except Exception as e:
                fehler = f"{type(e).__name__}: {e}"
            befund = bewerte_quelle(q["name"], int(q["gesamt"]), status,
                                    eintraege, fehler)
            if befund:
                befunde.append(befund)

        liefernd = len(aktive) - len(stumm)
        logger.info(f"Rechtsquellen: {liefernd} von {len(aktive)} aktiven Quellen "
                    f"haben in {QUELLEN_LEER_TAGE} Tagen geliefert, "
                    f"{len(stumm)} stumm, {len(befunde)} Befund(e).")
    finally:
        await conn.close()
    return befunde


def pruefe_datensicherung() -> list:
    """Liegt ein frischer, geprüfter Abzug vor?

    Die Sicherung schreibt bei JEDEM Ausstieg eine Marke, auch beim
    Fehlschlag. Damit lassen sich drei Zustände unterscheiden, die von aussen
    sonst gleich aussehen: sie lief und war gut, sie lief und scheiterte, sie
    lief gar nicht. Der dritte ist der gefährlichste — genau so verhielten
    sich der Banner-Ausfall, die Alt-Text-Speicherung und die Vault-Crons.

    `wiederherstellung_geprueft` ist die Angabe, auf die es ankommt. Ein Abzug,
    der nie zurückgespielt wurde, ist eine Vermutung; die Sicherung spielt ihn
    deshalb bei jedem Lauf in eine Wegwerf-Datenbank ein und vergleicht die
    Zeilen. Steht hier "nein", gibt es zwar eine Datei, aber keine Zusage.
    """
    if not SICHERUNG_MARKE.exists():
        return [("sicherung-nie-gelaufen",
                 f"Keine Marke der Datensicherung unter {SICHERUNG_MARKE}. "
                 "Entweder läuft der Cron nicht, oder er kam nie bis zum Ende.")]

    try:
        marke = json.loads(SICHERUNG_MARKE.read_text())
    except Exception as e:
        return [("sicherung-marke-unlesbar",
                 f"Marke der Datensicherung ist nicht lesbar: {e}")]

    befunde = []
    ergebnis = marke.get("ergebnis")
    if ergebnis not in ("erfolgreich", "uebersprungen"):
        befunde.append(("sicherung-fehlgeschlagen",
                        f"Letzte Datensicherung meldet '{ergebnis}': "
                        f"{marke.get('meldung', 'ohne Angabe')}"))

    if ergebnis == "erfolgreich" and marke.get("wiederherstellung_geprueft") != "ja":
        befunde.append(("sicherung-ungeprueft",
                        "Es gibt einen Abzug, aber die Wiederherstellungsprobe "
                        "ist nicht durchgelaufen. Eine Sicherung ohne Probe ist "
                        "eine Vermutung."))

    try:
        zeitpunkt = datetime.fromisoformat(
            marke.get("zeitpunkt", "").replace("Z", "+00:00"))
        alter = (datetime.now(zeitpunkt.tzinfo) - zeitpunkt).total_seconds() / 3600
        if alter > SICHERUNG_MAX_ALTER_STUNDEN:
            befunde.append(("sicherung-veraltet",
                            f"Letzte Datensicherung ist {alter:.0f} h alt "
                            f"(Grenze {SICHERUNG_MAX_ALTER_STUNDEN} h). "
                            "Der Cron läuft offenbar nicht mehr."))
    except (ValueError, TypeError):
        befunde.append(("sicherung-ohne-zeitpunkt",
                        "Marke der Datensicherung trägt keinen lesbaren Zeitpunkt."))

    return befunde


# Crons mit Marke (scripts/cron-lauf.sh): Name -> laengster erlaubter Abstand in
# Stunden. Wochenlaeufe: 7 Tage plus ein Tag Puffer. Eingetragen 01.12.2026
# (Entscheidung Daniel 30.11.2026, Punkt 22).
CRON_MARKEN_DIR = Path(os.getenv("WAECHTER_CRON_MARKEN", "/data/waechter"))
CRON_ERWARTET = {
    "farben": 8 * 24,       # Bannerfarben nachziehen, montags 05:20 UTC
    "pruefstand": 8 * 24,   # Pruefstand ueber den Bestand, sonntags 03:30 UTC
    # Seit 11.12.2026: beide Laeufe standen seit dem Serverumzug (11.11.) wegen
    # eines Rechtefehlers, 30 bzw. 2 Fehllaeufe, ohne dass es jemand sah.
    "wissen": 2 * 24,       # Wissens-Updater, taeglich 07:00
    "eurlex": 8 * 24,       # EUR-Lex-Crawler, montags 04:00
    # Seit 12.12.2026: die zugesagte woechentliche Pruefung haengt an diesem
    # Lauf. Faellt er aus, bleiben die Websites ungeprueft, ohne dass es
    # jemand merkt.
    "websitemonitor": 2 * 24,  # Website-Monitor, taeglich 04:30
}
# pruefstand-lauf.sh meldet mit Exitcode 1 eine neue Verdachtsart oder einen
# Score-Absturz: das IST der Befund, den Daniel sehen soll, mit eigenem Text.
CRON_BEFUND_TEXT = {
    ("pruefstand", 1): "Prüfstand: neue Verdachtsart oder Score-Absturz gegenüber dem vorigen Lauf "
                       "(Vergleich unter /home/clawd/pruefstand/laeufe/, letzter Lauf, vergleich.txt).",
}


def pruefe_cronlaeufe(jetzt=None) -> list:
    """Liefen die Wochen-Crons, und liefen sie sauber?

    Drei Zustaende wie bei der Datensicherung: lief und war gut, lief und
    scheiterte, lief nicht (Marke fehlt oder ist zu alt). Der dritte ist der,
    den ein Herzschlag-Waechter sonst nie sieht.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    befunde = []
    for name, max_stunden in CRON_ERWARTET.items():
        pfad = CRON_MARKEN_DIR / f"cron-{name}.json"
        if not pfad.exists():
            befunde.append((f"cron-{name}-nie-gelaufen",
                            f"Cron '{name}' hat keine Marke ({pfad}): nie gelaufen oder "
                            "ohne scripts/cron-lauf.sh eingetragen."))
            continue
        try:
            marke = json.loads(pfad.read_text())
            ende = datetime.fromisoformat(str(marke.get("ende", "")).replace("Z", "+00:00"))
        except Exception as e:
            befunde.append((f"cron-{name}-marke-unlesbar", f"Marke von Cron '{name}' nicht lesbar: {e}"))
            continue
        alter = (jetzt - ende).total_seconds() / 3600
        if alter > max_stunden:
            befunde.append((f"cron-{name}-veraltet",
                            f"Cron '{name}' lief zuletzt vor {alter:.0f} h (Grenze {max_stunden} h)."))
        rc = marke.get("exit")
        if rc not in (0, None):
            text = CRON_BEFUND_TEXT.get(
                (name, rc), f"Cron '{name}' endete mit Exitcode {rc} (Log /var/log/complyo-{name}.log).")
            befunde.append((f"cron-{name}-exit-{rc}", text))
    return befunde


async def pruefe_kernrouten() -> list:
    """
    Ruft die Kernrouten auf und meldet alles, was nicht 2xx antwortet.

    Ein 500 auf einer selten benutzten Seite erzeugt keinen Fehlerdruck und
    blieb deshalb unsichtbar. Diese Prüfung findet ihn beim ersten Lauf.
    Sie ist fail-open: ist der Aufruf selbst nicht möglich (kein aiohttp,
    Netz weg), gibt es genau einen Befund statt einer Fehlerflut.
    """
    befunde = []
    try:
        import aiohttp
    except Exception as e:
        return [("routen-pruefung-unmoeglich",
                 f"Kernrouten nicht prüfbar: {e}")]

    kopf = {}
    try:
        from auth_service import AuthService
        kopf = {"Authorization": "Bearer "
                + AuthService(None).create_access_token(WAECHTER_KONTO_ID)}
    except Exception as e:
        befunde.append(("routen-token",
                        f"Kein Prüf-Token für Konto {WAECHTER_KONTO_ID}: {e} — "
                        "die angemeldeten Routen bleiben ungeprüft."))

    zeitlimit = aiohttp.ClientTimeout(total=ROUTEN_ZEITLIMIT)
    kaputt = []
    async with aiohttp.ClientSession(timeout=zeitlimit) as sitzung:
        aufgaben = [(pfad, {}) for pfad in ROUTEN_OEFFENTLICH]
        if kopf:
            aufgaben += [(pfad, kopf) for pfad in ROUTEN_ANGEMELDET]
        for pfad, kopfzeilen in aufgaben:
            try:
                async with sitzung.get(ROUTEN_BASIS + pfad,
                                       headers=kopfzeilen) as antwort:
                    if antwort.status >= 300:
                        kaputt.append(f"{pfad} → {antwort.status}")
            except Exception as e:
                kaputt.append(f"{pfad} → nicht erreichbar ({type(e).__name__})")

    if kaputt:
        befunde.append((
            "kernrouten-" + ";".join(sorted(k.split(" ")[0] for k in kaputt)),
            "Kernrouten antworten nicht: " + "; ".join(kaputt),
        ))
    return befunde


# Probescan: die Kernfunktion selbst pruefen, nicht nur ihre Umgebung.
#
# Der Lasttest vom 03.09.2026 hat die Luecke gezeigt: nach acht gleichzeitigen
# Scans lieferte /api/analyze-preview nichts mehr, waehrend /api/health und
# /api/stripe/plans 60 von 60 Mal mit 200 antworteten. Der Waechter meldete
# "alles ruhig", das Produkt war tot.
#
# Ein Statuscheck allein reicht dafuer NICHT: _preview_scan_fehler() gibt bei
# jedem Scannerfehler ein gewoehnliches dict zurueck, FastAPI macht daraus
# HTTP 200 mit success:false. Wer nur den Code prueft, sieht gruen, waehrend
# jeder Kundenscan scheitert. Deshalb wird der Inhalt bewertet.
PROBESCAN_ZIEL = os.getenv("WAECHTER_PROBESCAN_ZIEL", "https://complyo.de")
PROBESCAN_ZEITLIMIT = int(os.getenv("WAECHTER_PROBESCAN_ZEITLIMIT", "120"))
# Gemessen am 03.09.2026: ein Scan von complyo.de dauert 16-18 s, unter Last
# von sechs gleichzeitigen Scans 33 s. Oberhalb davon ist etwas im Argen,
# auch wenn am Ende noch ein Ergebnis kommt.
PROBESCAN_WARNAB_S = 45

# Der Probescan ist Systemarbeit und soll nicht aus dem Vorschau-Topf bezahlt
# werden, der Interessenten gehoert (15.09.2026: 100 % des Vorschau-Verbrauchs
# kam aus diesem einen Selbstscan). Das Backend erkennt ihn an diesem Kopf.
# Fehlt das Geheimnis, bucht der Scan wie bisher auf den Vorschau-Topf — das ist
# der alte Zustand, kein Ausfall: der Waechter prueft weiter, nur die
# Kostenstelle stimmt dann nicht.
PROBESCAN_KOPF = "X-Complyo-Probescan"
PROBESCAN_TOKEN = (os.getenv("COMPLYO_PROBESCAN_TOKEN") or "").strip()

# Stuendlich ohne KI, einmal taeglich mit.
#
# Der Probescan beantwortet die Frage "laeuft der Scanpfad ueberhaupt". Dafuer
# zaehlen success, risk_categories, score und die Dauer, nicht die KI-Pruefung
# von Impressum und Datenschutz. Die kostete 24 x 0,0069 USD = 0,167 USD am Tag
# und damit 76 % der gesamten Tagesrechnung (gemessen 15.09.2026).
#
# Der KI-Pfad bleibt trotzdem bewacht, nur einmal je Tag statt 24-mal. Feste
# Stunde und kein Zustand auf Platte: eine Entscheidung, die man an der Uhr
# nachvollziehen kann, ist im Betrieb mehr wert als eine, die von einer Datei
# abhaengt, die auch fehlen kann.
PROBESCAN_MODUS_KOPF = "X-Complyo-Probescan-Modus"
PROBESCAN_KI_STUNDE = int(os.getenv("WAECHTER_PROBESCAN_KI_STUNDE", "3"))


def probescan_modus(stunde: int) -> str:
    """'vollstaendig' in der KI-Stunde, sonst 'sparsam'."""
    return "vollstaendig" if stunde == PROBESCAN_KI_STUNDE else "sparsam"


async def pruefe_scanpfad() -> list:
    """Fuehrt einen echten Scan aus und bewertet das Ergebnis inhaltlich."""
    try:
        import aiohttp
    except Exception as e:
        return [("probescan-unmoeglich", f"Probescan nicht ausführbar: {e}")]

    zeitlimit = aiohttp.ClientTimeout(total=PROBESCAN_ZEITLIMIT)
    begonnen = time.monotonic()
    try:
        async with aiohttp.ClientSession(timeout=zeitlimit) as sitzung:
            kopfzeilen = (
                {PROBESCAN_KOPF: PROBESCAN_TOKEN} if PROBESCAN_TOKEN else {}
            )
            modus = probescan_modus(datetime.utcnow().hour)
            if PROBESCAN_TOKEN:
                # Ohne Geheimnis wuerde das Backend den Modus ohnehin nicht
                # annehmen; dann lieber gar keinen Kopf als einen wirkungslosen.
                kopfzeilen[PROBESCAN_MODUS_KOPF] = modus
            async with sitzung.post(
                ROUTEN_BASIS + "/api/analyze-preview",
                json={"url": PROBESCAN_ZIEL},
                headers=kopfzeilen,
            ) as antwort:
                status = antwort.status
                try:
                    daten = await antwort.json()
                except Exception:
                    daten = None
    except asyncio.TimeoutError:
        return [("probescan-zeitlimit",
                 f"Probescan von {PROBESCAN_ZIEL} kam in "
                 f"{PROBESCAN_ZEITLIMIT}s zu keinem Ergebnis. Der Scanpfad "
                 "steht — Kernrouten können trotzdem grün sein.")]
    except Exception as e:
        return [("probescan-fehler",
                 f"Probescan von {PROBESCAN_ZIEL} nicht möglich: "
                 f"{type(e).__name__}: {e}")]

    dauer = time.monotonic() - begonnen
    befunde = []

    if status >= 300:
        return [("probescan-status",
                 f"Probescan antwortete mit HTTP {status} "
                 f"(nach {dauer:.0f}s).")]

    if not isinstance(daten, dict):
        return [("probescan-antwortform",
                 f"Probescan lieferte kein auswertbares JSON (HTTP {status}).")]

    # Der eigentliche Punkt: HTTP 200 heisst hier nichts.
    if daten.get("success") is not True:
        return [("probescan-erfolglos",
                 f"Probescan meldet success={daten.get('success')!r} bei "
                 f"HTTP {status}: {daten.get('message') or daten.get('error')}. "
                 "Genau dieser Fall bleibt bei einer reinen Statusprüfung "
                 "unsichtbar.")]

    kategorien = daten.get("risk_categories")
    if not isinstance(kategorien, list) or not kategorien:
        befunde.append(("probescan-leer",
                        "Probescan war erfolgreich, liefert aber keine "
                        "Risikokategorien — der Scan lief, hat aber nichts "
                        "gemessen."))

    if daten.get("score") is None:
        befunde.append(("probescan-ohne-score",
                        "Probescan liefert keinen Score."))

    if dauer > PROBESCAN_WARNAB_S:
        befunde.append((
            "probescan-langsam",
            f"Probescan brauchte {dauer:.0f}s (üblich 16-18s, unter Last 33s). "
            "Der Scanpfad ist überlastet, bevor er ausfällt.",
        ))

    return befunde


def pruefe_neustarts() -> list:
    """Meldet, was der Gesundheitswächter in den letzten 24 h neu gestartet hat.

    Ein automatischer Neustart repariert das Symptom. Bleibt er unerwähnt,
    verschwindet die Ursache aus dem Blick — dann läuft der Dienst scheinbar
    störungsfrei, während er stündlich neu gestartet wird.
    """
    pfad = "/data/waechter/neustarts.log"
    if not os.path.exists(pfad):
        return []

    grenze = int(time.time()) - 86400
    neustarts, aufgegeben = {}, {}
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                teile = zeile.split()
                if len(teile) < 3:
                    continue
                try:
                    wann = int(teile[0])
                except ValueError:
                    continue
                if wann < grenze:
                    continue
                ziel = neustarts if teile[2] == "neugestartet" else aufgegeben
                ziel[teile[1]] = ziel.get(teile[1], 0) + 1
    except Exception as e:
        return [("neustart-journal", f"Neustart-Journal nicht lesbar: {e}")]

    befunde = []
    if aufgegeben:
        befunde.append((
            "neustart-aufgegeben-" + ";".join(sorted(aufgegeben)),
            "Wiederholte Neustarts halfen nicht, der Wächter hat aufgegeben: "
            + ", ".join(f"{k} ({v}x)" for k, v in sorted(aufgegeben.items()))
            + ". Das braucht einen Menschen.",
        ))
    if neustarts:
        befunde.append((
            "neustart-" + ";".join(sorted(neustarts)),
            "In den letzten 24 h automatisch neu gestartet: "
            + ", ".join(f"{k} ({v}x)" for k, v in sorted(neustarts.items()))
            + ". Der Dienst läuft wieder, die Ursache ist damit nicht behoben.",
        ))
    return befunde


def pruefe_host_signale() -> list:
    """Vom Host-Wrapper mitgegebene Signale (docker ps / docker logs)."""
    befunde = []

    status = os.getenv("WAECHTER_CONTAINER_STATUS", "")
    kranke = [z for z in status.splitlines()
              if z.strip() and "(healthy)" not in z]
    if status and kranke:
        befunde.append((
            "container-" + ";".join(sorted(k.split(":")[0] for k in kranke)),
            "Container nicht healthy: " + "; ".join(kranke),
        ))

    try:
        fehler = int(os.getenv("WAECHTER_FEHLER_1H", "0"))
    except ValueError:
        fehler = 0
    if fehler > FEHLERDRUCK_JE_STUNDE:
        beispiele = os.getenv("WAECHTER_FEHLER_BEISPIELE", "").strip()
        befunde.append((
            "fehlerdruck",
            f"{fehler} ERROR-Zeilen im Backend-Log der letzten Stunde "
            f"(Schwelle {FEHLERDRUCK_JE_STUNDE})."
            + (f" Beispiele:\n{beispiele}" if beispiele else ""),
        ))
    return befunde


def pruefe_bezahlweg() -> list:
    """Kann überhaupt jemand bezahlen?

    Seit dem Launch-Audit vom 31.08.2026 steht Stripe auf einem Testschlüssel.
    Das ist kein technischer Ausfall, deshalb fiel es keinem Wächter auf: alle
    Routen antworten, der Checkout öffnet sich, nur echte Karten werden
    abgelehnt. Elf Tage lang stand der Punkt auf einer Entscheidungsliste,
    die niemand täglich liest. Ein Geschäftssignal, das den Umsatz auf null
    hält, gehört in denselben Kanal wie ein kranker Container. Gemeldet wird
    einmal am Tag (ERNEUT_NACH_STUNDEN), nicht stündlich.
    """
    if os.getenv("ENVIRONMENT", "production") != "production":
        return []
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not key:
        return [("stripe-schluessel-fehlt",
                 "STRIPE_SECRET_KEY ist nicht gesetzt: kein Bezahlweg.")]
    if key.startswith("sk_test_"):
        return [("stripe-testmodus",
                 "Stripe läuft mit Testschlüssel (sk_test_): kein Kunde kann bezahlen. "
                 "Umschalten mit scripts/stripe-live-umschalten.py, Ablauf in "
                 "planning/STRIPE_LIVE_CHECKLISTE.md.")]
    return []


def kennung_steht_dabei(html: str, site_id: str) -> bool:
    """Steht die Kennung der Site beim Einbau des Widgets?

    Nicht nach einer festen Schreibweise suchen. complyo.de baut das Widget
    ueber next/script ein; im ausgelieferten HTML steht die Kennung deshalb
    nicht als Attribut, sondern maskiert in der RSC-Nutzlast:
    data-site-id\\":\\"complyo-de\\". Der Waechter meldete beim ersten Lauf
    prompt einen Ausfall, den es nicht gab. Dieselbe Falle wie bei den
    maskierten Umlauten im Next-Bundle am 17.09.: gemessen wird, was im
    Browser ankommt, und das steht hier nicht in Anfuehrungszeichen, die
    ein grep kennt.

    Geprueft wird deshalb die Naehe: taucht die Kennung kurz hinter einem
    data-site-id auf, gilt sie als gesetzt. Das laesst jede Maskierung durch
    und faengt trotzdem den Fall, auf den es ankommt, naemlich den Schnipsel
    der Nachbarsite mit fremder Kennung.
    """
    stelle = html.find("data-site-id")
    while stelle != -1:
        if site_id in html[stelle:stelle + len("data-site-id") + KENNUNG_NAEHE]:
            return True
        stelle = html.find("data-site-id", stelle + 1)
    return False


def bewerte_einbau(site_id: str, seite: str, status: int, html: str) -> tuple:
    """Traegt die Seite das Widget, mit dem ihre Reparaturen ausgeliefert werden?

    Rueckgabe: (befund_text, None) oder (None, grund_fuer_unpruefbar).

    Geprueft wird das AUSGELIEFERTE HTML, nicht die Datenbank und nicht das
    Manifest. Beides sagte am 18.09.2026 fuer panoart360.de und
    osteopathie-limbach.de "freigegeben" und "hier sind die Reparaturen".
    Im Browser stand davon nichts, weil auf keiner der beiden Seiten je ein
    complyo-Skript eingebaut worden war (Git-Historie beider Auftritte:
    kein einziger Commit mit api.complyo.de).

    Zwei Dinge muessen stimmen, nicht nur eines: die Adresse des Widgets UND
    die passende Kennung. Ein Skript mit fremder data-site-id laedt zwar,
    holt aber ein fremdes Manifest, also derselbe stille Ausfall mit
    einem gruenen Haken davor.
    """
    if status is None:
        return None, "nicht erreichbar"
    if status >= 400:
        return None, f"HTTP {status}"
    if WIDGET_ADRESSE not in html:
        return (f"{site_id}: freigegebene Reparaturen, aber {seite} bindet "
                f"{WIDGET_ADRESSE} nicht ein. Die Fixes stehen im Manifest "
                f"und erreichen die Seite nie."), None
    if not kennung_steht_dabei(html, site_id):
        return (f"{site_id}: {seite} laedt accessibility.js, aber ohne "
                f"data-site-id=\"{site_id}\". Das Widget holt damit das "
                f"Manifest einer anderen Kennung oder gar keines."), None
    return None, None


COOKIE_WIDGET_ADRESSE = "cookie-compliance.js"


def bewerte_banner_leer(site_id: str, status, html: str) -> str:
    """Befundtext, wenn die Seite den Cookie-Banner mit DIESER Kennung einbindet."""
    if status is None or status >= 400:
        return ""
    if COOKIE_WIDGET_ADRESSE in html and kennung_steht_dabei(html, site_id):
        return (f"{site_id}: der Cookie-Banner ist eingebunden, die Konfiguration wurde aber nie "
                f"gescannt. Besucher sehen leere Kategorien und koennen nichts einwilligen. "
                f"Abhilfe: docker exec complyo-backend python tools/rescan_alle.py --site {site_id} --anwenden")
    return ""


async def pruefe_banner_leer() -> list:
    """Banner Stufe 3 (Plan complyo-banner-verlaesslich): Banner sichtbar, Liste leer.

    Gefaehrlich ist nicht die leere Liste (die Selbstabschaltung laesst den Banner
    dann weg, wenn der Scan nichts fand), sondern die NIE gescannte Konfiguration:
    dann darf der Banner nicht weg und zeigt leere Kategorien. Gemessen wird am
    ausgelieferten HTML, ob die Seite das Banner-Widget mit ihrer Kennung einbindet.
    Einmal taeglich im Fenster der Einbaupruefung.
    """
    if datetime.now().hour != EINBAU_PRUEFSTUNDE:
        return []
    import asyncpg
    try:
        import aiohttp
    except Exception as e:
        return [("banner-leer-unpruefbar", f"Banner-Pruefung nicht moeglich: {e}")]
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        zeilen = await conn.fetch(
            "SELECT site_id, last_scan_url FROM cookie_banner_configs "
            "WHERE is_active = true AND scan_completed_at IS NULL ORDER BY site_id")
    finally:
        await conn.close()
    befunde = []
    zeitlimit = aiohttp.ClientTimeout(total=EINBAU_ZEITLIMIT)
    async with aiohttp.ClientSession(timeout=zeitlimit) as sitzung:
        for zeile in zeilen:
            site_id = zeile["site_id"]
            seite = zeile["last_scan_url"]
            if not seite:
                kopf, _, endung = site_id.rpartition("-")
                if not kopf or not endung.isalpha():
                    continue
                seite = f"https://{kopf}.{endung}"
            if not str(seite).startswith("http"):
                seite = f"https://{seite}"
            try:
                async with sitzung.get(seite, headers={"User-Agent": EINBAU_KENNUNG},
                                       allow_redirects=True) as antwort:
                    status, html = antwort.status, await antwort.text()
            except Exception:
                continue  # unerreichbare Kundenseite ist ein eigenes Thema
            text = bewerte_banner_leer(site_id, status, html)
            if text:
                befunde.append((f"banner-leer:{site_id}", text))
    return befunde


async def pruefe_einbau() -> list:
    """Freigegebene Reparaturen, die ihre Seite nie erreichen.

    Der Wirkungs-Herzschlag (Pruefung 2) kann das nicht finden: er bemerkt,
    dass ein Widget AUFHOERT zu melden. Eine Site, die noch nie gemeldet hat,
    weil dort nie eines eingebaut wurde, hat keinen Herzschlag, den er
    vermissen koennte. Genau so blieben panoart360.de (seit 07.08.2026) und
    osteopathie-limbach.de (seit 31.08.2026) unbemerkt: gescannt, repariert,
    freigegeben, im Manifest, und im Browser null Wirkung.

    Laeuft einmal taeglich (EINBAU_PRUEFSTUNDE), nicht stuendlich: der Einbau
    einer Seite aendert sich nicht im Stundentakt, und der Waechter soll
    keine Kundenserver abklappern.
    """
    if datetime.now().hour != EINBAU_PRUEFSTUNDE:
        return []

    import asyncpg
    try:
        import aiohttp
    except Exception as e:
        return [("einbau-pruefung-unmoeglich",
                 f"Einbau der Widgets nicht pruefbar: {e}")]

    conn = await asyncpg.connect(DATABASE_URL)
    try:
        # Adresse je Site aus den Fixes selbst, nicht aus tracked_websites:
        # osteopathie-limbach-de hat Fixes und Scans, steht dort aber gar
        # nicht drin. Wer die Liste aus der Ueberwachungstabelle zieht,
        # prueft ausgerechnet die vergessenen Sites nicht.
        zeilen = await conn.fetch(
            """
            SELECT site_id, min(page_url) AS seite, sum(n) AS fixes
            FROM (
                SELECT site_id, page_url, count(*) n
                  FROM accessibility_document_fixes
                 WHERE status = 'approved' AND page_url LIKE 'http%'
                 GROUP BY 1, 2
                UNION ALL
                SELECT site_id, page_url, count(*) n
                  FROM accessibility_alt_text_fixes
                 WHERE status = 'approved' AND page_url LIKE 'http%'
                 GROUP BY 1, 2
                UNION ALL
                SELECT site_id, page_url, count(*) n
                  FROM accessibility_link_fixes
                 WHERE status = 'approved' AND page_url LIKE 'http%'
                 GROUP BY 1, 2
            ) q
            GROUP BY site_id
            ORDER BY site_id
            """
        )
        # Zweiter Befund derselben Klasse: eine Site mit freigegebenen
        # Reparaturen, die in keiner Ueberwachung steht, wird nie wieder
        # gescannt. Ihre Fixes veralten still mit der Seite.
        ungetrackt = await conn.fetch(
            """
            SELECT DISTINCT f.site_id, min(f.page_url) AS seite
              FROM accessibility_document_fixes f
             WHERE f.status = 'approved' AND f.page_url LIKE 'http%'
               AND NOT EXISTS (
                   SELECT 1 FROM tracked_websites t
                    WHERE rtrim(t.url, '/') = rtrim(f.page_url, '/')
               )
             GROUP BY f.site_id
            """
        )
    finally:
        await conn.close()

    befunde = []
    for zeile in ungetrackt:
        befunde.append((
            f"einbau-ungetrackt:{zeile['site_id']}",
            f"{zeile['site_id']}: freigegebene Reparaturen, aber {zeile['seite']} "
            f"steht in keiner ueberwachten Website. Die Seite wird nicht mehr "
            f"nachgescannt, die Fixes veralten mit ihr.",
        ))

    zeitlimit = aiohttp.ClientTimeout(total=EINBAU_ZEITLIMIT)
    unpruefbar = []
    async with aiohttp.ClientSession(timeout=zeitlimit) as sitzung:
        for zeile in zeilen:
            site_id, seite = zeile["site_id"], zeile["seite"]
            status, html = None, ""
            try:
                async with sitzung.get(seite, headers={"User-Agent": EINBAU_KENNUNG},
                                       allow_redirects=True) as antwort:
                    status = antwort.status
                    html = await antwort.text()
            except Exception as e:
                unpruefbar.append(f"{site_id} ({e.__class__.__name__})")
                continue
            text, grund = bewerte_einbau(site_id, seite, status, html)
            if text:
                befunde.append((f"einbau-fehlt:{site_id}", text))
            elif grund:
                unpruefbar.append(f"{site_id} ({grund})")

    # Fail-open: eine unerreichbare Kundenseite ist ein eigenes Thema und darf
    # die Pruefung der anderen nicht zu einer Fehlerflut machen.
    if unpruefbar:
        befunde.append(("einbau-unpruefbar",
                        "Einbau nicht pruefbar auf: " + ", ".join(unpruefbar)))
    return befunde

def baue_telegram_text(befunde: list) -> str:
    zeilen = [f"• {text}" for _, text in befunde]
    return (f"⚠️ complyo-Wächter: {len(befunde)} Befund(e)\n\n"
            + "\n\n".join(zeilen)
            + "\n\nJeder Befund wird höchstens einmal je 24 h gemeldet.")


def sende_telegram(befunde: list) -> bool:
    """Bot-API direkt über stdlib — keine neue Abhängigkeit, 10s-Timeout."""
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT):
        return False
    import urllib.request

    daten = json.dumps({
        "chat_id": TELEGRAM_CHAT,
        "text": baue_telegram_text(befunde)[:4000],  # Telegram-Limit 4096
        "disable_web_page_preview": True,
    }).encode()
    anfrage = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        data=daten, headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=10) as antwort:
            ok = json.loads(antwort.read()).get("ok", False)
        if not ok:
            logger.error("Telegram-API antwortete mit ok=false")
        return bool(ok)
    except Exception as e:
        logger.error(f"Telegram-Versand fehlgeschlagen: {e}")
        return False


def sende_mail(befunde: list) -> bool:
    from email_service import email_service

    zeilen = [f"• {text}" for _, text in befunde]
    text = ("Der complyo-Betriebswächter hat Auffälligkeiten gefunden:\n\n"
            + "\n\n".join(zeilen)
            + "\n\nJeder Befund wird höchstens einmal je 24 h gemeldet.")
    html = ("<h2>complyo-Betriebswächter</h2><ul>"
            + "".join(f"<li>{text}</li>" for _, text in befunde)
            + "</ul><p>Jeder Befund wird höchstens einmal je 24&nbsp;h gemeldet.</p>")
    return email_service._send_email(
        to_email=EMPFAENGER,
        subject=f"⚠️ complyo-Wächter: {len(befunde)} Befund(e)",
        html_body=html,
        text_body=text,
    )


def sende_alarm(befunde: list) -> list:
    """Telegram zuerst (Wunsch-Kanal), Mail zusätzlich; ein Kanal genügt.

    Liefert die Kanäle, die WIRKLICH zugestellt haben — nicht die, die es
    versucht haben. Ein „verschickt" über einem gescheiterten Versand ist
    dieselbe Lüge, die den Mail-Demo-Modus wochenlang unsichtbar hielt.
    """
    getragen = []
    if sende_telegram(befunde):
        getragen.append("Telegram")
    if sende_mail(befunde):
        getragen.append("Mail")
    return getragen


async def main() -> int:
    befunde = []
    try:
        befunde.extend(await pruefe_datenbank())
    except Exception as e:
        befunde.append(("datenbank-unerreichbar",
                        f"Datenbank-Checks fehlgeschlagen: {e}"))
    try:
        befunde.extend(await pruefe_kernrouten())
        befunde.extend(await pruefe_aussen_ohne_anmeldung())
        befunde.extend(await pruefe_scanpfad())
        befunde.extend(pruefe_neustarts())
    except Exception as e:
        befunde.append(("routen-pruefung-abgestuerzt",
                        f"Kernrouten-Prüfung fehlgeschlagen: {e}"))
    try:
        befunde.extend(await pruefe_ki_modelle())
    except Exception as e:
        befunde.append(("ki-probe-abgestuerzt",
                        f"Probe der KI-Modelle fehlgeschlagen: {e}"))
    try:
        befunde.extend(await pruefe_rechtsquellen())
    except Exception as e:
        befunde.append(("quellen-pruefung-abgestuerzt",
                        f"Pruefung der Rechtsquellen fehlgeschlagen: {e}"))
    try:
        befunde.extend(pruefe_datensicherung())
    except Exception as e:
        befunde.append(("sicherung-pruefung-abgestuerzt",
                        f"Prüfung der Datensicherung fehlgeschlagen: {e}"))
    try:
        befunde.extend(await pruefe_einbau())
    except Exception as e:
        befunde.append(("einbau-pruefung-abgestuerzt",
                        f"Prüfung des Widget-Einbaus fehlgeschlagen: {e}"))
    try:
        befunde.extend(await pruefe_banner_leer())
    except Exception as e:
        befunde.append(("banner-leer-pruefung-abgestuerzt", f"Prüfung leerer Banner fehlgeschlagen: {e}"))
    try:
        befunde.extend(pruefe_cronlaeufe())
    except Exception as e:
        befunde.append(("cron-pruefung-abgestuerzt", f"Prüfung der Cron-Läufe fehlgeschlagen: {e}"))
    befunde.extend(pruefe_host_signale())
    befunde.extend(pruefe_bezahlweg())

    if not befunde:
        logger.info("Alles ruhig — kein Befund.")
        return 0

    state = lade_state()
    frisch = dedupliziere(befunde, state, datetime.now())
    speichere_state(state)

    if not frisch:
        logger.info(f"{len(befunde)} Befund(e), alle bereits gemeldet.")
        return 0

    for schluessel, text in frisch:
        logger.warning(f"BEFUND {schluessel}: {text}")

    getragen = sende_alarm(frisch)
    if getragen:
        logger.info(f"Alarm mit {len(frisch)} Befund(en) zugestellt über: "
                    + ", ".join(getragen))
        return 0
    logger.error("KEIN Kanal hat zugestellt (Telegram und Mail gescheitert) — "
                 "Befunde stehen oben im Log.")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
