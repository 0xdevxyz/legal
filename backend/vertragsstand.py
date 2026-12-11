"""
Die aktuellen Fassungen der Vertragstexte. Eine Quelle im Backend.

Die Registrierung protokolliert seit dem 10.09.2026, welche AGB- und
AVV-Fassung ein Kunde angenommen hat (vertragsannahmen). Bis dahin stand die
Fassung nur im Dashboard (register/page.tsx) und in der Landing
(lib/vertragsstand.ts). Das Backend konnte deshalb nicht sagen, ob eine
protokollierte Annahme noch die aktuelle Fassung betrifft, und genau das
braucht das Gate fuer die Bestandskonten: 16 Konten haben den AVV nie
angenommen, ohne ihn darf complyo fuer sie keine Besucherdaten verarbeiten.

Wer eine Fassung aendert, aendert sie hier UND in
dashboard-react/src/lib/vertragsstand.ts UND in
landing-react/src/lib/vertragsstand.ts. Der Waechter in
tests/test_vertragsstand.py vergleicht die drei.
"""

# Die AGB-Fassung ist das Datum der letzten inhaltlichen Aenderung am
# veroeffentlichten Text (landing-react/src/app/agb/page.tsx), und dasselbe
# Datum steht dort als "Stand". Bis zum 11.12.2026 stand hier "2026-09-01",
# die Seite nannte den 10.09., und der Text war zuletzt am 01.10.2026
# geaendert worden (Gerichtsstand Markkleeberg, 8eaf50f; davor Nettopreise
# am 02.09. und die AVV-Klausel am 10.09.). Der Nachweis der ersten Kaeuferin
# nannte damit eine Fassung, die so nie angezeigt wurde.
AGB_VERSION = "2026-10-01"
AVV_VERSION = "2026-09-10"
