"""Écrit fonds.json : des images de séries rangées par appli (Netflix, Disney+, CANAL+…). L'accueil montre une image de
l'appli sélectionnée, tirée au hasard à chaque ouverture. Lancé chaque matin par .github/workflows/fonds.yml.

Sans clé (par défaut) : TVmaze, gratuit et sans compte. Des séries connues en France, plus les séries qui sortent en ce
moment sur les grandes plateformes, chacune avec jusqu'à deux de ses fonds en 16:9.
Avec le secret TMDB_TOKEN (facultatif) : les films et séries tendance de TMDB à la place (sans rangement par appli).
Les images restent chez TVmaze ou TMDB : fonds.json n'en garde que l'adresse, le titre et l'année.
"""
import datetime
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PER_SHOW = 2           # fonds gardés par série
MAX_ITEMS = 400

# ---------------------------------------------------------------- TVmaze (sans compte)
TVMAZE = "https://api.tvmaze.com"
# Par appli : identifiant TVmaze de la série, et son titre français quand il diffère. "" = pour les autres applis.
# Le rangement suit où la série se regarde en France.
SERIES = {
    "netflix": {2993: None, 53647: "Mercredi", 27436: "La Casa de Papel", 50701: None, 28276: None, 43687: None,
                3594: None, 42966: "La Chronique des Bridgerton", 41632: None, 55138: "Arcane", 46065: None, 17861: None,
                36795: None, 305: None, 2705: None, 13417: None, 26856: None, 53277: None, 44042: None, 51112: None,
                38753: "Avatar, le dernier maître de l'air", 30960: None, 42062: None, 52429: None, 56512: None,
                60213: "La Diplomate", 6127: None, 36282: None, 45121: None, 269: None, 169: None, 618: None},
    "prime": {15299: None, 33352: "Les Anneaux de Pouvoir", 49041: None, 43031: None, 37196: None, 62998: None,
              35083: "La Roue du temps", 45834: None, 5079: None, 28717: None, 55352: None, 53541: None, 1871: None},
    "disney": {38963: None, 52341: None, 41007: None, 48108: "Percy Jackson et les Olympiens", 63234: None, 52343: None,
               58948: None, 43518: None, 41748: None, 54198: None, 48830: None, 37336: None, 83: "Les Simpson",
               67: None, 55350: None, 28152: None, 7209: "Bref."},
    "apple": {44933: None, 44458: None, 45039: None, 38052: None, 35951: "Fondation", 59248: None, 61235: None},
    "hbo": {46562: None, 44778: None, 82: None, 23470: None, 51394: None, 28826: None, 60920: None, 42846: None,
            34685: None, 1371: None, 5: None},
    "canal": {6131: "Le Bureau des Légendes", 53410: None, 2086: None, 37166: None, 3386: None, 78627: None,
              7941: None, 51285: None, 25245: None, 20412: None},
    "paramount": {36672: None, 59344: None, 50415: None, 45840: None, 53777: None, 35158: None, 48090: None},
    "tf1": {54780: "HPI", 41563: None, 49213: None, 34409: None, 55723: None, 32938: None},
    "francetv": {7098: "Dix pour cent", 46972: None, 19039: None, 26950: None, 54223: None},
    "m6": {7092: None, 59829: None, 21003: None, 46463: None},
    "arte": {53401: "En thérapie", 61267: None},
    "": {526: None, 431: None, 49: None, 73: None, 29: None, 335: None},
}
# Les nouveautés : sorties cette semaine sur ces chaînes, et populaires (poids TVmaze) ; rangées avec leur appli.
CHANNELS = {"netflix": "netflix", "prime video": "prime", "amazon prime video": "prime", "disney+": "disney",
            "hulu": "disney", "fx": "disney", "fx on hulu": "disney", "apple tv": "apple", "apple tv+": "apple",
            "hbo": "hbo", "hbo max": "hbo", "max": "hbo", "canal+": "canal", "paramount+": "paramount", "tf1": "tf1",
            "france 2": "francetv", "france 3": "francetv", "france.tv": "francetv", "m6": "m6", "arte": "arte"}


def tvmaze(path: str):
    for attempt in range(4):
        try:
            req = urllib.request.Request(TVMAZE + path, headers={"User-Agent": "tv-accueil (github.com/axlade/tv-accueil)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429:          # trop de requêtes : on attend un peu
                raise
            time.sleep(3 + attempt * 3)
        finally:
            time.sleep(0.55)           # TVmaze : 20 requêtes par 10 secondes
    raise RuntimeError("TVmaze ne répond plus")


def airing_now(known: set) -> dict:
    """Les séries populaires qui sortent cette semaine sur les grandes plateformes : {id: appli}."""
    found, today = {}, datetime.date.today()
    for d in range(-3, 5):
        day = (today + datetime.timedelta(days=d)).isoformat()
        for path in (f"/schedule/web?date={day}", f"/schedule?date={day}&country=US", f"/schedule?date={day}&country=FR"):
            try:
                episodes = tvmaze(path)
            except Exception as e:
                print("planning", path, e)
                continue
            for ep in episodes:
                s = (ep.get("_embedded") or {}).get("show") or ep.get("show") or {}
                where = ((s.get("webChannel") or {}).get("name") or (s.get("network") or {}).get("name") or "").lower()
                if (where in CHANNELS and (s.get("weight") or 0) >= 95 and s.get("id") not in known
                        and s.get("type") in ("Scripted", "Animation") and s.get("id")):
                    found[s["id"]] = CHANNELS[where]
    return found


def backgrounds(images: list) -> list:
    """Les fonds en 16:9 d'au moins 1280 px, les plus proches de 1920 px d'abord (les 4K sont lourdes pour la télé)."""
    found = []
    for im in images:
        o = (im.get("resolutions") or {}).get("original") or {}
        w, h = o.get("width") or 0, o.get("height") or 1
        url = o.get("url") or ""
        if (im.get("type") != "background" or w < 1280 or w > 4000 or not 1.55 <= w / h <= 2.0
                or not url.startswith("https://static.tvmaze.com/")):
            continue
        found.append((abs(w - 1920) + (0 if im.get("main") else 200), url))
    return [url for _, url in sorted(found)]


def from_tvmaze() -> list:
    wanted = {show_id: (app, fr) for app, shows in SERIES.items() for show_id, fr in shows.items()}
    new = airing_now(set(wanted))
    print(f"nouveautés retenues : {len(new)}")
    wanted.update({show_id: (app, None) for show_id, app in new.items()})
    out = []
    for show_id, (app, fr) in wanted.items():
        try:
            s = tvmaze(f"/shows/{show_id}?embed[]=images&embed[]=akas")
        except Exception as e:
            print("série", show_id, e)
            continue
        emb = s.get("_embedded") or {}
        aka = next((a["name"] for a in emb.get("akas") or [] if (a.get("country") or {}).get("code") == "FR"), None)
        kind = "Série" if s.get("type") in ("Scripted", "Animation", "Documentary") else "Émission"
        for image in backgrounds(emb.get("images") or [])[:PER_SHOW]:
            out.append({"title": fr or aka or s.get("name", ""), "kind": kind, "year": (s.get("premiered") or "")[:4],
                        "image": image, "source": "TVmaze", "app": app, "new": show_id in new})
    random.shuffle(out)
    out.sort(key=lambda it: not it["new"])
    return out


# ---------------------------------------------------------------- TMDB (avec une clé, facultatif)
TMDB = "https://api.themoviedb.org/3"
TMDB_IMAGE = "https://image.tmdb.org/t/p/w1280"


def tmdb(path: str, token: str, **params) -> dict:
    params.setdefault("language", "fr-FR")
    headers = {"Accept": "application/json"}
    if len(token) <= 40:
        params["api_key"] = token
    else:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(f"{TMDB}{path}?{urllib.parse.urlencode(params)}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def from_tmdb(token: str) -> list:
    films, series = [], []
    for page in (1, 2):
        for kind, path, bucket in (("Film", "/trending/movie/week", films), ("Série", "/trending/tv/week", series)):
            for r in tmdb(path, token, page=page).get("results", []):
                title = r.get("title") or r.get("name")
                if r.get("adult") or not r.get("backdrop_path") or not title:
                    continue
                date = r.get("release_date") or r.get("first_air_date") or ""
                bucket.append({"title": title, "kind": kind, "year": date[:4],
                               "image": TMDB_IMAGE + r["backdrop_path"], "source": "TMDB", "app": ""})
    return [it for pair in zip(films, series) for it in pair] + films[len(series):] + series[len(films):]


def main() -> int:
    token = os.environ.get("TMDB_TOKEN", "").strip()
    items = from_tmdb(token) if token else from_tvmaze()
    seen, unique = set(), []
    for it in items:
        if it["image"] not in seen:
            seen.add(it["image"])
            unique.append(it)
    data = {"updated": datetime.date.today().isoformat(), "items": unique[:MAX_ITEMS]}
    with open("fonds.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    count = {}
    for it in data["items"]:
        count[it["app"] or "autres"] = count.get(it["app"] or "autres", 0) + 1
    print(f"fonds.json : {len(data['items'])} images ({'TMDB' if token else 'TVmaze'}) :", count)
    return 0 if data["items"] else 1


if __name__ == "__main__":
    sys.exit(main())
