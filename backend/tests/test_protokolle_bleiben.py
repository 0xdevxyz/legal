"""Die Container-Logs ueberleben den Rollout und sind nach 14 Tagen weg.

Am 11.12.2026 sollte geklaert werden, woran die ersten zwei Konten einer
zahlenden Kundin hingen. Das Backend-Log reichte nur bis zum letzten
Container-Tausch am selben Nachmittag zurueck: Docker loescht mit dem
Standardtreiber json-file das Log, sobald `docker compose up` den Container
ersetzt. Seitdem schreiben Backend, Dashboard und Landing ueber den
syslog-Treiber an rsyslog auf dem Server (scripts/protokolle/), und
logrotate loescht nach 14 Tagen.

Die 14 Tage sind keine Wahl, sondern eine Zusage: Die Datenschutzerklaerung
sagt, die Server-Protokolle werden spaetestens nach 14 Tagen geloescht. Diese
Tests halten Compose, rsyslog, logrotate und die Erklaerung beieinander.
"""
import os
import re

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
WURZEL = os.path.abspath(os.path.join(BACKEND, '..'))
DIENSTE = ('backend', 'landing', 'dashboard')


def _lies(*teile):
    with open(os.path.join(WURZEL, *teile), encoding='utf-8') as f:
        return f.read()


def _dienstblock(compose, name):
    """Text des Dienstes `name` unter services: bis zum naechsten Dienst."""
    m = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)", compose, re.M | re.S)
    assert m, f"Dienst {name} fehlt in docker-compose.yml"
    return m.group(1)


def test_compose_schickt_die_drei_dienste_an_rsyslog():
    compose = _lies('docker-compose.yml')
    anker = re.search(r"^x-protokoll: &protokoll\n((?:  .*\n)+)", compose, re.M)
    assert anker, "x-protokoll-Anker fehlt"
    block = anker.group(1)
    assert re.search(r"^  driver: syslog$", block, re.M)
    assert 'syslog-address: "udp://127.0.0.1:5514"' in block
    assert 'tag: "{{.Name}}"' in block
    for name in DIENSTE:
        teil = _dienstblock(compose, name)
        assert f"container_name: complyo-{name}" in teil
        assert re.search(r"^    logging: \*protokoll$", teil, re.M), (
            f"{name}: ohne logging: *protokoll verschwindet sein Log beim naechsten Rollout")


def test_rsyslog_lauscht_nur_auf_loopback_und_kennt_die_container():
    conf = _lies('scripts', 'protokolle', '30-complyo.conf')
    eingaenge = re.findall(r'input\(type="imudp"[^)]*\)', conf)
    assert len(eingaenge) == 1
    assert 'address="127.0.0.1"' in eingaenge[0] and 'port="5514"' in eingaenge[0]
    assert 'ruleset="complyo"' in eingaenge[0]
    for name in DIENSTE:
        assert f'$programname == "complyo-{name}"' in conf
    # Fremde Kennungen werden verworfen, nichts faellt ins Systemlog durch.
    assert re.search(r"\n    stop\n\}", conf)


def test_logrotate_loescht_spaetestens_nach_14_tagen():
    regel = _lies('scripts', 'protokolle', 'logrotate-complyo')
    assert '/var/log/complyo/*.log' in regel
    assert re.search(r"^\s+daily$", regel, re.M)
    rotate = int(re.search(r"^\s+rotate (\d+)$", regel, re.M).group(1))
    maxage = int(re.search(r"^\s+maxage (\d+)$", regel, re.M).group(1))
    # aktuelle Datei (hoechstens ein Tag) plus `rotate` gedrehte Tage
    assert rotate + 1 <= 14
    assert maxage <= 14


def test_datenschutzerklaerung_nennt_dieselbe_frist():
    seite = _lies('landing-react', 'src', 'app', 'datenschutz', 'page.tsx')
    assert 'Die Server-Protokolle werden spätestens nach 14 Tagen gelöscht.' in seite
