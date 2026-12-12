"""Écrit fonds.json : les films et séries du moment (TMDB), dont l'accueil prend une image de fond à chaque ouverture.

Lancé chaque jour par .github/workflows/fonds.yml. La clé TMDB vient du secret du dépôt TMDB_TOKEN : le jeton de
lecture (« API Read Access Token », long) ou la clé API v3 (32 caractères). Elle n'apparaît jamais dans le site.
Les images restent chez TMDB (image.tmdb.org) : fonds.json n'en garde que l'adresse, le titre et l'année.
"""
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://api.themoviedb.org/3"
IMAGE = "https://image.tmdb.org/t/p/w1280"
MAX_ITEMS = 40


def get(path: str, token: str, **params) -> dict:
    params.setdefault("language", "fr-FR")
    headers = {"Accept": "application/json"}
    if len(token) <= 40:                      # clé API v3
        params["api_key"] = token
    else:                                     # jeton de lecture v4
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(params)}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def items(results: list, kind: str) -> list:
    out = []
    for r in results:
        if r.get("adult") or not r.get("backdrop_path"):
            continue
        title = r.get("title") or r.get("name") or ""
        date = r.get("release_date") or r.get("first_air_date") or ""
        if title:
            out.append({"title": title, "kind": kind, "year": date[:4], "image": IMAGE + r["backdrop_path"]})
    return out


def main() -> int:
    token = os.environ.get("TMDB_TOKEN", "").strip()
    if not token:
        print("Pas de clé TMDB : ajoute le secret TMDB_TOKEN dans Settings > Secrets and variables > Actions.")
        return 1
    films, series = [], []
    for page in (1, 2):
        films += items(get("/trending/movie/week", token, page=page).get("results", []), "Film")
        series += items(get("/trending/tv/week", token, page=page).get("results", []), "Série")
    # Un film, une série, un film... sans doublon d'image.
    mixed, seen = [], set()
    for pair in zip(films, series):
        for it in pair:
            if it["image"] not in seen:
                seen.add(it["image"])
                mixed.append(it)
    mixed += [it for it in films + series if it["image"] not in seen]
    data = {"updated": datetime.date.today().isoformat(), "source": "TMDB", "items": mixed[:MAX_ITEMS]}
    with open("fonds.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"fonds.json : {len(data['items'])} images ({len(films)} films, {len(series)} séries trouvés)")
    return 0 if data["items"] else 1


if __name__ == "__main__":
    sys.exit(main())
