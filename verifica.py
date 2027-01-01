"""Verifica di una localizzazione di PossGame.

Esempio di uso locale con Python 3.10 o successivo

    python verifica.py originale.apk PossGame.apk

Confronta i dati narrativi e i media. La verifica della firma e le prove
su Android sono indipendenti. Nessun dato viene inviato in rete.
"""
import argparse
import hashlib
import re
import xml.etree.ElementTree as ET
from collections import Counter
from itertools import zip_longest
from pathlib import Path
from zipfile import ZipFile

TEXT_TAGS = set("p run italic title desc large bold b q rideBatSenses".split())
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".wav", ".ogg", ".so"}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def media(archive):
    # La ricompilazione può cambiare i nomi delle risorse e l'ordine nello ZIP.
    return Counter(
        (Path(path).suffix, hashlib.sha256(archive.read(path)).digest())
        for path in archive.namelist()
        if Path(path).suffix.lower() in MEDIA
    )


def compare_xml(path, left, right, counts):
    a = ET.fromstring(left)
    b = ET.fromstring(right)
    quest_text = set()
    for entry in a.findall("entry"):
        if entry.findtext("key") in {"strQuestTitle", "strQuestDesc"}:
            quest_text.add(entry.find("value"))
    for n, (x, y) in enumerate(zip_longest(a.iter(), b.iter()), 1):
        where = f"{path}, elemento {n}"
        require(x is not None and y is not None, f"Numero di elementi diverso in {where}")
        require(x.tag == y.tag and len(x) == len(y), f"Struttura diversa in {where}")
        ax, ay = x.attrib.copy(), y.attrib.copy()
        if "text" in ax:
            require(x.tag in {"choice", "link", "command", "book", "other"} and "text" in ay, f"Testo non previsto in {where}")
            t, u = ax.pop("text"), ay.pop("text")
            require(bool(t.strip()) == bool(u.strip()), f"Opzione vuota in {where}")
            require(re.findall(r"\d+", t) == re.findall(r"\d+", u),
                    f"Valore numerico cambiato in {where}")
            counts["Scelte" if x.tag == "choice" else "Altri pulsanti"] += 1
            counts["Scelte con testo modificato"] += int(x.tag == "choice" and t != u)
        require(ax == ay, f"Attributi diversi in {where}")
        if x.tag not in TEXT_TAGS and x not in quest_text:
            require((x.text or "").strip() == (y.text or "").strip(),
                    f"Campo di controllo diverso in {where}")
        for old, new in ((x.text, y.text), (x.tail, y.tail)):
            require(bool((old or "").strip()) == bool((new or "").strip()),
                    f"Testo mancante o aggiunto in {where}")
            if (old or "").strip() != (new or "").strip():
                counts["Testi modificati"] += 1
        counts["Elementi XML"] += 1
    counts["File XML"] += 1


def check(original, translated):
    counts = Counter()
    with ZipFile(original) as a, ZipFile(translated) as b:
        require(b.testzip() is None, "Errore CRC nel pacchetto")
        require(len(b.namelist()) == len(set(b.namelist())), "Percorsi duplicati nello ZIP")
        assets = {n for n in a.namelist() if n.startswith("assets/")}
        require(assets == {n for n in b.namelist() if n.startswith("assets/")},
                "Elenco degli asset diverso")
        for path in sorted(assets):
            if path.endswith(".xml"):
                compare_xml(path, a.read(path), b.read(path), counts)
            else:
                require(a.read(path) == b.read(path), f"Asset diverso in {path}")
        original_media = media(a)
        require(original_media == media(b), "Differenze nei media o nelle librerie native")
        counts["Media e librerie identici"] = sum(original_media.values())
        for path in a.namelist():
            if re.fullmatch(r"classes\d+\.dex", path):
                require(a.read(path) == b.read(path), f"Codice secondario diverso in {path}")
        require(counts["Testi modificati"] and counts["Scelte con testo modificato"],
                "Nessuna localizzazione rilevata")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originale", type=Path)
    parser.add_argument("tradotto", type=Path)
    args = parser.parse_args()
    for key, value in check(args.originale, args.tradotto).items():
        print(key, value)
