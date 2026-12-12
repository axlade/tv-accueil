# tv-accueil

Mon écran d'accueil pour une télé Hisense VIDAA, fait avec [cleanyourtv-vidaa](https://github.com/gilbertmsipha/cleanyourtv-vidaa) (MIT), traduit en français.
La télé l'ouvre depuis sa tuile « Home ». Police Outfit : SIL Open Font License (`fonts/OFL.txt`).

Le fond montre une image de série de l'appli sélectionnée. Chaque matin, `.github/workflows/fonds.yml` écrit `fonds.json` depuis [TVmaze](https://www.tvmaze.com/api) (sans compte, données CC BY-SA), ou depuis TMDB si le secret `TMDB_TOKEN` existe ; les images restent chez eux.
