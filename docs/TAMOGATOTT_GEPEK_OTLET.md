# Ötlet: Támogatott gépek és tesztelt játékok

Állapot: csak ötlet, még nincs elkezdve. (2026-11-16)

## Mi ez?

Egy párbeszédablak (QDialog) a Launcherben, ami felsorolja, hogy a program
mely gépeken és mely játékokkal működik külön beállítás nélkül.

Példa a szövegre:
"Ez a Launcher a következő gépeken működik konfigurálás nélkül a következő
játékokkal: ..."

## Hogyan működne?

1. A program felismeri a gépet a modellszám (gyártó + típusnév) alapján.
   A Linux ezt eltárolja, a program ki tudja olvasni.
2. A tesztelt gépek listája:
   - a két saját laptop, amin teszteltük
   - a haver asztali gépe
3. A tesztelt játékok listája, gépenként.
4. Ha a gép ÉS a játék is szerepel a listán:
   katt-katt, kész, lehet játszani. Az előre elkészített beállításokat
   használja a program.
5. Ha valamelyik nem szerepel a listán:
   játék felvételekor a program bekéri a Wine beállításokat és mindent,
   ami kell (a mostani, végigvezetős működés).

## Fontos szempontok

- "Tesztelt" címkét használjunk, ne "garantált" ígéretet: a gép típusa
  mellett számít a Linux verziója, a videokártya-illesztő és a Wine verziója.
  Egy frissítés után a lista elavulhat.
- Érdemes felírni, mikor volt kipróbálva (dátum vagy verziószám).
- A gépek és játékok listája külön fájlban legyen, ne a programba beleírva.
  Így új gépet vagy játékot úgy lehet felvenni, hogy a programhoz nem kell
  hozzányúlni.

## Amit most NEM csinálunk

- Nincs közös feltöltés (mint a Lutrisnál), nincs szerver, nincs GitHub.
  A listát kézzel, saját tesztek alapján bővítjük.
