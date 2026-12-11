"""Eine Adresse darf in mehreren Konten stehen, je Konto nur einmal.

Anlass (12.12.2026, Konto 42): tracked_websites.url war ueber ALLE Konten
eindeutig (tracked_websites_url_key). Wer eine Adresse eintrug, die schon in
einem anderen Konto lag, konnte sie nie anlegen: der INSERT scheiterte, die
Einrichtung blieb bei "Noch keine Website angelegt". Das trifft genau den
Agenturfall, in dem Agentur und Kunde dieselbe Seite fuehren.

Wem das Banner und die Einwilligungen einer Adresse gehoeren, regelt weiter der
Erstbesitz in cookie_banner_configs (site_id), nicht diese Tabelle.

Revision ID: 0041_website_je_konto
Revises: 0040_knopftexte_kurz
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0041_website_je_konto"
down_revision: Union[str, None] = "0040_knopftexte_kurz"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE tracked_websites DROP CONSTRAINT IF EXISTS tracked_websites_url_key")
    op.execute(
        "ALTER TABLE tracked_websites "
        "ADD CONSTRAINT tracked_websites_konto_url_key UNIQUE (user_id, url)"
    )


def downgrade() -> None:
    # Scheitert mit Absicht, sobald eine Adresse in zwei Konten steht.
    op.execute("ALTER TABLE tracked_websites DROP CONSTRAINT IF EXISTS tracked_websites_konto_url_key")
    op.execute("ALTER TABLE tracked_websites ADD CONSTRAINT tracked_websites_url_key UNIQUE (url)")
