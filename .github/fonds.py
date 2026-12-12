"""Écrit fonds.json : des images de séries (et de films avec une clé TMDB), dont l'accueil prend une au hasard à chaque
ouverture. Lancé chaque matin par .github/workflows/fonds.yml.

Sans clé (par défaut) : TVmaze, gratuit et sans compte. Des séries connues en France, plus les séries qui sortent en ce
moment sur les grandes plateformes, chacune avec un de ses fonds en 16:9.
Avec le secret TMDB_TOKEN (facultatif) : les films et séries tendance de TMDB à la place.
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

MAX_ITEMS = 60

# ---------------------------------------------------------------- TVmaze (sans compte)
TVMAZE = "https://api.tvmaze.com"
# Séries connues en France : identifiant TVmaze, et le titre français quand il diffère.
SERIES = {2993: None, 53647: "Mercredi", 27436: "La Casa de Papel", 50701: None, 28276: None, 43687: None, 3594: None,
          42966: "La Chronique des Bridgerton", 46562: None, 44778: None, 82: None, 38963: None, 52341: None, 41007: None,
          54198: None, 44933: None, 44458: None, 6131: "Le Bureau des Légendes", 41632: None, 55138: "Arcane", 46065: None,
          269: None, 169: None, 618: None, 15299: None, 33352: "Les Anneaux de Pouvoir", 49041: None, 37336: None,
          23470: None, 51394: None, 28826: None, 17861: None, 36795: None, 305: None, 2705: None, 13417: None, 26856: None,
          53277: None, 43031: None, 60920: None, 42846: None, 54780: "HPI", 7098: "Dix pour cent", 41563: None, 526: None,
          431: None, 49: None, 73: None, 29: None, 32938: None, 45039: None, 38052: None, 35951: "Fondation", 63234: None,
          48108: "Percy Jackson et les Olympiens", 36672: None, 48830: None, 34685: None, 44042: None, 51112: None,
          38753: "Avatar, le dernier maître de l'air", 30960: None, 42062: None, 52429: None, 56512: None,
          60213: "La Diplomate", 335: None, 1371: None, 5: None, 1871: None, 51285: None, 6127: None, 7092: None}
# Les nouveautés retenues : sorties en ce moment sur ces plateformes, et populaires (poids TVmaze).
PLATFORMS = {"netflix", "disney+", "prime video", "apple tv", "apple tv+", "hbo", "hbo max", "max", "canal+", "paramount+"}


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


def airing_now() -> dict:
    """Les séries qui sortent cette semaine sur les grandes plateformes : {id: None}."""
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
                if (where in PLATFORMS and (s.get("weight") or 0) >= 95
                        and s.get("type") in ("Scripted", "Animation") and s.get("id")):
                    found[s["id"]] = None
    return found


def background(images: list) -> str | None:
    """Un fond en 16:9 d'au moins 1280 px, le plus proche de 1920 px (les 4K sont lourdes pour la télé)."""
    best = None
    for im in images:
        o = (im.get("resolutions") or {}).get("original") or {}
        w, h = o.get("width") or 0, o.get("height") or 1
        if im.get("type") != "background" or w < 1280 or w > 4000 or not 1.55 <= w / h <= 2.0 or not o.get("url"):
            continue
        score = abs(w - 1920) + (0 if im.get("main") else 200)
        if best is None or score < best[0]:
            best = (score, o["url"])
    return best and best[1]


def from_tvmaze() -> list:
    new = airing_now()
    print(f"nouveautés retenues : {len(new)}")
    wanted = dict(SERIES)
    wanted.update({k: v for k, v in new.items() if k not in wanted})
    out = []
    for show_id, fr in wanted.items():
        try:
            s = tvmaze(f"/shows/{show_id}?embed[]=images&embed[]=akas")
        except Exception as e:
            print("série", show_id, e)
            continue
        image = background((s.get("_embedded") or {}).get("images") or [])
        if not image or not image.startswith("https://static.tvmaze.com/"):
            continue
        aka = next((a["name"] for a in (s.get("_embedded") or {}).get("akas") or []
                    if (a.get("country") or {}).get("code") == "FR"), None)
        out.append({"title": fr or aka or s.get("name", ""), "kind": "Série", "year": (s.get("premiered") or "")[:4],
                    "image": image, "source": "TVmaze", "new": show_id in new})
    # Les nouveautés d'abord, puis le reste dans le désordre.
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
                               "image": TMDB_IMAGE + r["backdrop_path"], "source": "TMDB"})
    mixed = [it for pair in zip(films, series) for it in pair] + films[len(series):] + series[len(films):]
    return mixed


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
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"fonds.json : {len(data['items'])} images ({'TMDB' if token else 'TVmaze'})")
    return 0 if data["items"] else 1


if __name__ == "__main__":
    sys.exit(main())
