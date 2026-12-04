"""Kurze Knopftexte im Einwilligungsbanner.

Anlass (Daniel, 04.12.2026): "Nur essenzielle Cookies akzeptieren" bricht auf dem
Handy (375 px) auf drei Zeilen um und laesst im Einstellungsfenster kaum Platz fuer
die Dienstliste. Der Standard heisst jetzt "Nur notwendige" und "Einstellungen".

Die langen Texte standen nicht nur als Vorgabe im Code, sondern wurden beim Anlegen
in jede Konfiguration geschrieben (cookie_banner_configs.texts). Umgestellt wird
nur, was woertlich die alte Vorgabe ist; ein Text, den ein Kunde selbst
geschrieben hat, bleibt stehen. Englisch kam ueber die Vorgabe des Designers im
Dashboard hinein und wird genauso behandelt.

Reine Datenaenderung, kein Schema. revision der Konfiguration wird nicht gezaehlt:
an der Einwilligung selbst (Dienste, Kategorien) aendert sich nichts.

Kein Rueckweg: nach der Umstellung laesst sich nicht mehr unterscheiden, wer den
kurzen Text von der Vorgabe hat und wer ihn selbst gewaehlt hat.

Revision ID: 0040_knopftexte_kurz
Revises: 0039_farben_automatisch
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0040_knopftexte_kurz"
down_revision: Union[str, None] = "0039_farben_automatisch"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (Sprache, Feld, alte Vorgabe, neue Vorgabe)
UMSTELLUNG = (
    ("de", "reject_all", "Nur essenzielle Cookies akzeptieren", "Nur notwendige"),
    ("de", "settings", "Individuelle Datenschutzeinstellungen", "Einstellungen"),
    ("en", "reject_all", "Accept essential cookies only", "Reject all"),
    ("en", "settings", "Individual privacy settings", "Settings"),
)


def anweisungen():
    """Die UPDATE-Anweisungen, je Sprache und Feld eine. Texte sind feste
    Konstanten ohne Anfuehrungszeichen, deshalb ohne Bindung lesbar."""
    for sprache, feld, alt, neu in UMSTELLUNG:
        yield (
            "UPDATE cookie_banner_configs "
            f"SET texts = jsonb_set(texts::jsonb, '{{{sprache},{feld}}}', '\"{neu}\"'::jsonb) "
            f"WHERE texts::jsonb -> '{sprache}' ->> '{feld}' = '{alt}'"
        )


def upgrade() -> None:
    for sql in anweisungen():
        op.execute(sql)


def downgrade() -> None:
    pass
