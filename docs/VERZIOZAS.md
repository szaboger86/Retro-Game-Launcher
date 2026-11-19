# Verziózás

A verzió egyetlen helyen van: `apps/version_info.py` → `APP_VERSION`. Ebből dolgozik a
.deb-építés, a metainfo, a Névjegy ablak és a dokumentáció.

## Formátum: `FŐ.MELLÉK.JAVÍTÁS` (pl. 0.5.0)

| Rész | Mikor nő | Példa |
|---|---|---|
| **FŐ** | Az 1.0 az első „kész”, mindennapi használatra szánt kiadás. Utána csak akkor nő, ha a régi adatok (játéklista, beállítások) nem vihetők át kézi lépés nélkül. | 0.x → 1.0 |
| **MELLÉK** | Új funkció vagy új támogatott játék / profil. A javítás-szám ilyenkor 0-ra áll. | 0.4.1 → 0.5.0 |
| **JAVÍTÁS** | Csak hibajavítás, szövegjavítás, dokumentáció, új funkció nélkül. | 0.5.0 → 0.5.1 |

## Mikor és hol emeljük

- **A `dev` ágon**, közvetlenül a tesztcsomag (preview .deb) építése előtt, külön commitban:
  `Verzió X.Y.Z`.
- Egy verziószám egyszer kerül kiadásra. Ha a preview-teszt után javítani kell, a következő
  build javítás-számot emel (0.5.0 → 0.5.1).
- A `main` ágra a `dev`-ből kerül a kipróbált verzió. Ott már nem emelünk, a stabil csomag
  ugyanazt a számot kapja.

## Csatornák

- **preview** (`build_deb.sh preview`): a `dev` ág tesztcsomagja. A verziója
  `X.Y.Z~previewÉÉÉÉHHNNÓÓPP`, ez kisebbnek számít, mint a stabil `X.Y.Z`. Így a stabil
  kiadás felülírja, a következő preview-build pedig frissítésnek számít.
- **stable** (`build_deb.sh stable`, a `main` ágon): a kipróbált kiadás.

## Előzmények

- 0.4.0: demó és teljes kiadás kezelése
- 0.4.1: javítások
- 0.5.0: Támogatott játékok ablak, Red Alert- és Worms 2-profil, ISO-autorun felismerés
  (Flash/Setup.Now menük), Wine Mono és kiegészítők automatikus telepítése, profilfüggő
  telepítési tájékoztató, Wine Mono előletöltés az első indítás varázslóban, a programmal
  szállított borítóképek, 32 bites GStreamer-ellenőrzés
