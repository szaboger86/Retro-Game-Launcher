# Verziózás

A verzió a **git tag-ből** jön (`v0.8.1` → `0.8.1`), kézzel nem kell karbantartani. Az
`apps/version_info.py` → `APP_VERSION` olvassa ki; ebből dolgozik a .deb-építés, a metainfo,
a Névjegy ablak és a dokumentáció.

Források sorrendben: a csomagba a `build_deb.sh` által beírt érték (`_FROZEN_VERSION`), a
git-repó (`git describe`), a `git archive` által kitöltött érték (`.gitattributes`
export-subst, a .git nélküli build-mappához), végül `0.0.0+ismeretlen`.
A tag utáni commitoknál a verzió `0.8.1+5.gabc1234` (5 commit a `v0.8.1` óta).

## Formátum: `FŐ.MELLÉK.JAVÍTÁS` (pl. 0.5.0)

| Rész | Mikor nő | Példa |
|---|---|---|
| **FŐ** | Az 1.0 az első „kész”, mindennapi használatra szánt kiadás. Utána csak akkor nő, ha a régi adatok (játéklista, beállítások) nem vihetők át kézi lépés nélkül. | 0.x → 1.0 |
| **MELLÉK** | Új funkció vagy új támogatott játék / profil. A javítás-szám ilyenkor 0-ra áll. | 0.4.1 → 0.5.0 |
| **JAVÍTÁS** | Csak hibajavítás, szövegjavítás, dokumentáció, új funkció nélkül. | 0.5.0 → 0.5.1 |

## Új verzió kiadása

1. A kipróbált változat a `main` ágon van (merge a `preview`-ból).
2. Tag a `main` ág tetejére: `git tag -a v0.8.2 -m "Retro Game Launcher 0.8.2"`.
3. A `preview` és a `dev` ágat léptesd előre a `main`-re (`git merge --ff-only main`), különben
   a tag-et nem látják, és a verziójuk `0.0.0+ismeretlen` lesz.
4. `git push origin main preview dev v0.8.2` (a tag-et külön kell pusholni).

Egy verziószám egyszer kerül kiadásra. Ha a preview-teszt után javítani kell, a következő tag
javítás-számot emel (0.5.0 → 0.5.1).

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
