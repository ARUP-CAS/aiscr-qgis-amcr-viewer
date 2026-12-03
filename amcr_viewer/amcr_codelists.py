# -*- coding: utf-8 -*-
import csv
import os
import time
import xml.etree.ElementTree as ET  # nosec

import requests
from qgis.core import Qgis, QgsMessageLog

# Define paths for the plugin and its codelists directory
PLUGIN_DIR = os.path.dirname(__file__)
CODELISTS_DIR = os.path.join(PLUGIN_DIR, 'codelists')
BASE_URL_AMCR = "https://api.aiscr.cz/2.2/oai"
BASE_URL_DA = "https://digiarchiv.aiscr.cz/api/search/query"
OUTPUT_FILE = os.path.join(CODELISTS_DIR, 'heslar.csv')

slovnicek = {
    'obdobi': (BASE_URL_AMCR, 'heslo:obdobi'),
    'typ_akce': (BASE_URL_AMCR, 'heslo:akce_typ'),
    'areal': (BASE_URL_AMCR, 'heslo:areal'),
    'kraj': (BASE_URL_AMCR, 'ruian_kraj'),
    'organizace': (BASE_URL_AMCR, 'organizace'),
    'okres': (BASE_URL_AMCR, 'ruian_okres'),
    'katastr': (BASE_URL_AMCR, 'ruian_katastr'),
    'pian_presnost': (BASE_URL_AMCR, 'heslo:pian_presnost'),
    'typ_lokality': (BASE_URL_AMCR, 'heslo:lokalita_typ'),
    'druh_lokality': (BASE_URL_AMCR, 'heslo:lokalita_druh'),
    'jistota': (BASE_URL_AMCR, 'heslo:jistota_urceni'),
    'lokalita_zachovalost': (BASE_URL_AMCR, 'heslo:stav_dochovani'),
    'pristupnost': (BASE_URL_AMCR, 'heslo:pristupnost'),
    'nalez_kategorie': (BASE_URL_AMCR, 'heslo:predmet_druh_kat'),
    'druh_nalezu': (BASE_URL_AMCR, 'heslo:predmet_druh'),
    'specifikace': (BASE_URL_AMCR, 'heslo:predmet_specifikace'),
    'nalezove_okolnosti': (BASE_URL_AMCR, 'heslo:nalezove_okolnosti'),
    'vedouci': (BASE_URL_DA, 'f_vedouci'),
    'nalezce': (BASE_URL_DA, 'f_nalezce'),
}

NS = {
    'oai': 'http://www.openarchives.org/OAI/2.0/',
    'dc': 'http://purl.org/dc/elements/1.1/',
    'oai_dc': 'http://www.openarchives.org/OAI/2.0/oai_dc/',
    'amcr': 'https://api.aiscr.cz/schema/amcr/2.2/',
}

# Entities of the native oai_amcr format that hold a codelist item
_AMCR_ENTITIES = ('heslo', 'ruian_kraj', 'ruian_okres', 'ruian_katastr',
                  'organizace')
_AMCR_PREFIX = '{' + NS['amcr'] + '}'


def ensure_codelists_dir():
    """Creates the codelists directory if it does not exist."""
    if not os.path.exists(CODELISTS_DIR):
        os.makedirs(CODELISTS_DIR)


def parse_codelist_file(filename, target_dict=None):
    """
    Reads a CSV codelist file and populates
    the target dictionary grouped by categories.
    """
    if target_dict is None:
        target_dict = {}

    path = os.path.join(CODELISTS_DIR, filename)

    # Return early if the file doesn't exist to avoid missing file errors
    if not os.path.exists(path):
        return target_dict

    try:
        # Open the file using standard UTF-8 encoding
        with open(path, encoding='utf-8') as f:
            reader = csv.reader(f, delimiter=';')

            # Skip the CSV header row
            next(reader, None)

            # Iterate through rows and extract label, code, and category
            for row in reader:
                if len(row) >= 3:
                    label = row[0].strip()
                    code = row[1].strip()
                    cat = row[2].strip()
                    clean = code if code else None

                    # Initialize a new dictionary for a category if encountered
                    # for the first time
                    if cat not in target_dict:
                        target_dict[cat] = {}

                    # Assign the extracted code to the corresponding label
                    # within the category
                    target_dict[cat][label] = clean

    except Exception as e:
        QgsMessageLog.logMessage(
            f"AMČR Codelist Read Error for {filename}: {e}",
            "AMČR", Qgis.MessageLevel.Critical)

    return target_dict


def load_all_data():
    """Loads the codelist during plugin startup."""
    ensure_codelists_dir()
    categorized_data = {k: {} for k in slovnicek}
    parse_codelist_file('heslar.csv', categorized_data)
    return categorized_data


def _facet_name(item):
    """
    Returns the value of one facet item from the Digiarchive API.

    Digiarchive v4.1.0 (Solr 10, json.nl=arrarr) returns facet items as
    ["value", count] pairs; older versions returned {"name": "value", ...}
    objects. Both shapes are accepted so the plugin works against either.
    """
    if isinstance(item, dict):
        return item.get("name")
    if isinstance(item, (list, tuple)) and item:
        return item[0]
    return None


def _is_access_code(text):
    """True for a one-letter access level code such as "A" or "D"."""
    return bool(text) and len(text) == 1 and text.isalpha()


def _parse_dc(metadata):
    """
    Reads one codelist item from an oai_dc:dc element.

    Returns (code, name, access_code) or None when metadata is None.
    access_code is the one-letter title used by the pristupnost set.
    """
    if metadata is None:
        return None
    identifier_el = metadata.find('dc:identifier', NS)
    kod = identifier_el.text if identifier_el is not None else ""

    # Title – filter out system labels "AMČR - ..."
    titles = metadata.findall('dc:title', NS)
    nazev = ""
    for t in titles:
        if (
            t.text
            and not t.text.startswith("AMČR -")
            and not t.text.startswith(" AMČR -")
        ):
            nazev = t.text
            break
    # If no title passed the filter, fall back to the first available one
    if not nazev and titles:
        nazev = titles[0].text

    zkratka = next(
        (t.text for t in titles if _is_access_code(t.text)), None)
    return kod, nazev, zkratka


def _amcr_text(entity, tag):
    """Stripped text of a direct amcr:<tag> child, or None."""
    el = entity.find('amcr:' + tag, NS)
    if el is None or not el.text or not el.text.strip():
        return None
    return el.text.strip()


def _parse_amcr(amcr_el):
    """
    Reads one codelist item from an amcr:amcr element (oai_amcr format).

    The AMČR OAI server has been seen answering metadataPrefix=oai_dc with
    this format (issues #89, #96). Returns (code, name, access_code) with
    the same values the oai_dc format gives, or None when the entity is
    unknown or lacks its code or name.

    Lookups are direct children of the entity on purpose: amcr:heslo is
    both the entity and the child holding its name.
    """
    if amcr_el is None:
        return None
    entity = next(
        (child for child in amcr_el
         if child.tag.startswith(_AMCR_PREFIX)
         and child.tag[len(_AMCR_PREFIX):] in _AMCR_ENTITIES),
        None)
    if entity is None:
        return None
    if entity.tag == _AMCR_PREFIX + 'heslo':
        kod = _amcr_text(entity, 'ident_cely')
        nazev = _amcr_text(entity, 'heslo')
        zkratka = _amcr_text(entity, 'zkratka')
        if not _is_access_code(zkratka):
            zkratka = None
    else:
        kod = (_amcr_text(entity, 'ident_cely')
               or _amcr_text(entity, 'kod'))
        nazev = _amcr_text(entity, 'nazev')
        zkratka = None
    if not kod or not nazev:
        return None
    return kod, nazev, zkratka


def _log_formats(api_set, amcr_count, skipped):
    """Logs once per set when records did not come as oai_dc."""
    if amcr_count:
        QgsMessageLog.logMessage(
            f"Set {api_set}: {amcr_count} záznamů přišlo ve formátu "
            "oai_amcr místo oai_dc, čtu je z něj.",
            "AMČR", Qgis.MessageLevel.Info)
    if skipped:
        QgsMessageLog.logMessage(
            f"Set {api_set}: {skipped} záznamů v neznámém formátu "
            "přeskočeno.",
            "AMČR", Qgis.MessageLevel.Warning)


def fetch_set(base_url, internal_name, api_set, task=None):
    dataset = []
    amcr_count = 0
    skipped = 0
    params_amcr = {
        "verb": "ListRecords",
        "metadataPrefix": "oai_dc",
        "set": api_set
    }
    params_da = {
        "entity": "samostatny_nalez" if internal_name == "nalezce" else "akce",
        "rows": 0,
        "noFacets": "false",
        "onlyFacets": "true"
    }

    while True:
        # Check for cancellation at each iteration
        if task and task.isCanceled():
            return None

        try:
            if "digiarchiv" not in base_url:
                response = requests.get(
                    base_url, params=params_amcr, timeout=30
                )
                response.raise_for_status()
                root = ET.fromstring(response.content)  # nosec

                records = root.findall('.//oai:record', NS)
                for rec in records:
                    header = rec.find('oai:header', NS)
                    if (header is not None
                            and header.get('status') == 'deleted'):
                        continue  # deleted records carry no metadata
                    parsed = _parse_dc(rec.find('.//oai_dc:dc', NS))
                    if parsed is None:
                        parsed = _parse_amcr(rec.find('.//amcr:amcr', NS))
                        if parsed is None:
                            skipped += 1
                            continue
                        amcr_count += 1
                    kod, nazev, zkratka = parsed

                    if internal_name in ('okres', 'katastr'):
                        kod = nazev

                    if internal_name == 'pristupnost':
                        # Skip records without a valid one-letter code –
                        # a None code would end up in the CSV and later
                        # in the API filter as the string "None"
                        kod = zkratka
                        if not kod:
                            continue

                    dataset.append({
                        'Název': nazev,
                        'Kód': kod,
                        'Kategorie': internal_name
                    })

                # Pagination
                token = root.find('.//oai:resumptionToken', NS)
                if token is not None and token.text:
                    params_amcr = {
                        "verb": "ListRecords",
                        "resumptionToken": token.text
                    }
                    time.sleep(0.5)
                else:
                    _log_formats(api_set, amcr_count, skipped)
                    break

            else:
                response = requests.get(base_url, params=params_da, timeout=30)
                response.raise_for_status()
                data_json = response.json()

                records = data_json['facet_counts']['facet_fields'][api_set]

                for r in records:

                    nazev = _facet_name(r)
                    if not nazev:
                        continue

                    dataset.append({
                            'Název': nazev,
                            'Kód': nazev,
                            'Kategorie': internal_name
                        })

                break

        except Exception as e:
            # A partial set (e.g. pagination interrupted halfway) would
            # silently drop codes – report the whole set as failed instead
            # and let the caller keep the previous values
            QgsMessageLog.logMessage(
                f"Chyba u setu {api_set}: {e}",
                "AMČR", Qgis.MessageLevel.Warning)
            return []

    return dataset


def _read_existing_rows():
    """
    Returns the rows of the current heslar.csv grouped by category, so a set
    that fails to download can keep its previous values.
    """
    rows = {}
    if not os.path.exists(OUTPUT_FILE):
        return rows
    try:
        with open(OUTPUT_FILE, encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f, delimiter=';'):
                cat = (row.get('Kategorie') or '').strip()
                if cat:
                    rows.setdefault(cat, []).append(row)
    except Exception as e:
        QgsMessageLog.logMessage(
            f"Nelze načíst stávající hesláře: {e}",
            "AMČR", Qgis.MessageLevel.Warning)
    return rows


def download_heslare(task=None, failed=None):
    """
    Fetches the codelists from the AMČR API and saves it to a CSV file.

    A set that fails or comes back empty keeps its rows from the current
    heslar.csv instead of being wiped; its name is appended to ``failed``
    (if given) so the caller can warn the user.
    """
    ensure_codelists_dir()
    existing = _read_existing_rows()
    all_data = []
    total_sets = len(slovnicek)
# index, (interni, api_nazev)
    for index, (key, value) in enumerate(slovnicek.items()):

        base_url = value[0]
        interni = key
        api_nazev = value[1]

        # Check if the user cancelled the task via the QGIS taskbar
        if task and task.isCanceled():
            return False

        QgsMessageLog.logMessage(
            f"Zpracovávám kategorii: {interni}...",
            "AMČR", Qgis.MessageLevel.Info)

        # Pass the task correctly to the updated fetch function
        data = fetch_set(base_url, interni, api_nazev, task=task)

        if data is None:
            return False  # Cancelled mid-download

        if not data:
            # Never replace a working codelist with nothing – an API change
            # would otherwise silently empty the filter in the dialog
            old = existing.get(interni, [])
            QgsMessageLog.logMessage(
                f"Heslář '{interni}' se nepodařilo stáhnout, "
                f"ponechávám předchozí hodnoty ({len(old)} položek).",
                "AMČR", Qgis.MessageLevel.Warning)
            if failed is not None:
                failed.append(interni)
            data = old

        all_data.extend(data)

        # Report progress (0-100)
        if task:
            progress = (index + 1) / total_sets * 100
            task.setProgress(progress)

    # Save to CSV
    with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as f:
        fieldnames = ['Název', 'Kód', 'Kategorie']
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=';',
                                extrasaction='ignore')
        writer.writeheader()
        writer.writerows(all_data)

    return True


def refresh_globals():
    """Reloads data from files into the global variables."""
    data = load_all_data()

    OBDOBI.clear()
    OBDOBI.update(data.get('obdobi', {}))
    TYP_AKCE.clear()
    TYP_AKCE.update(data.get('typ_akce', {}))
    AREAL.clear()
    AREAL.update(data.get('areal', {}))
    KRAJE.clear()
    KRAJE.update(data.get('kraj', {}))
    ORGANIZACE.clear()
    ORGANIZACE.update(data.get('organizace', {}))
    OKRESY.clear()
    OKRESY.update(data.get('okres', {}))
    KATASTRY.clear()
    KATASTRY.update(data.get('katastr', {}))
    VEDOUCI.clear()
    VEDOUCI.update(data.get('vedouci', {}))
    PIAN_PRESNOST.clear()
    PIAN_PRESNOST.update(data.get('pian_presnost', {}))
    TYP_LOKALITY.clear()
    TYP_LOKALITY.update(data.get('typ_lokality', {}))
    DRUH_LOKALITY.clear()
    DRUH_LOKALITY.update(data.get('druh_lokality', {}))
    JISTOTA.clear()
    JISTOTA.update(data.get('jistota', {}))
    LOKALITA_ZACHOVALOST.clear()
    LOKALITA_ZACHOVALOST.update(data.get('lokalita_zachovalost', {}))
    PRISTUPNOST.clear()
    PRISTUPNOST.update(data.get('pristupnost', {}))
    NALEZ_KATEGORIE.clear()
    NALEZ_KATEGORIE.update(data.get('nalez_kategorie', {}))
    DRUH_NALEZU.clear()
    DRUH_NALEZU.update(data.get('druh_nalezu', {}))
    SPECIFIKACE.clear()
    SPECIFIKACE.update(data.get('specifikace', {}))
    NALEZOVE_OKOLNOSTI.clear()
    NALEZOVE_OKOLNOSTI.update(data.get('nalezove_okolnosti', {}))
    NALEZCE.clear()
    NALEZCE.update(data.get('nalezce', {}))


# Initialize empty dicts that will be populated immediately below
OBDOBI = {}
TYP_AKCE = {}
AREAL = {}
KRAJE = {}
ORGANIZACE = {}
OKRESY = {}
KATASTRY = {}
VEDOUCI = {}
PIAN_PRESNOST = {}
TYP_LOKALITY = {}
DRUH_LOKALITY = {}
JISTOTA = {}
LOKALITA_ZACHOVALOST = {}
PRISTUPNOST = {}
NALEZ_KATEGORIE = {}
DRUH_NALEZU = {}
SPECIFIKACE = {}
NALEZOVE_OKOLNOSTI = {}
NALEZCE = {}

refresh_globals()
