# Funkce kamer Xiaomi v přímé integraci Home Assistantu

V tabulce jsou oddělené schopnosti popsané výrobcem, funkce v přímé integraci a výsledky z konkrétních zkoušek. Podrobnosti a logy jsou v [záznamu přejímek](HA-DIRECT-PILOT.md).

## Rozšíření ovládání z C302

C201, C701, C400 a AW300 mají v přímém HA stejnou lištu jako C302. Ikony **Pohyb**, **Osoba** a **Zvíře** odpovídají samostatným binárním senzorům, které vyhodnocují místní video v HA. Při ztrátě obrazu se senzory označí jako nedostupné. V nové instalaci se zapínají po jednotlivých entitách. Pro osobu a zvíře stačí jeden [model YOLOX-Tiny v HA](HA-DIRECT-PILOT.md#osoba-a-zvíře-v-obraze-c302). Zapnuté senzory drží místní stream kamery otevřený.

| Kamera | Nastavení dostupná v integraci pro region `de` |
| --- | --- |
| C201 | Soukromí, kontrolka, noční režim, tři přepínače AI detekce, stav a režim záznamu na SD. Firmware uvádí stav karty jako číselný kód bez přiřazených významů. [Profil MIoT](https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:camera:0000A01C:xiaomi-c201:1:0000D070) |
| C701 | Soukromí, kontrolka, noční režim, tři přepínače AI detekce, stav a režim záznamu na SD. Experimentální přehrávání do reproduktoru vyžaduje zapnutí mikrofonu a hovoru C701 v možnostech integrace. [Profil MIoT](https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:camera:0000A01C:chuangmi-079ae2:2:0000D070) |
| C400 | Soukromí jako vypnutí obrazu, kontrolka, noční režim, sledování pohybu kamerou, stav a režim záznamu na SD. [Profil MIoT](https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:camera:0000A01C:chuangmi-039a04:1) |
| AW300 | Kontrolka, noční režim, sledování pohybu kamerou, stav a režim záznamu na SD. Režim záznamu vyžaduje podporu čtení vlastnosti z profilu MIoT v2. [Profil MIoT](https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:camera:0000A01C:mxiang-mod13:2) |

Jednorázová sonda z testovacího HA dne 2. 12. 2026 nenašla použitelnou místní trasu k žádné z těchto čtyř kamer. Fyzické ověření nových funkcí čeká na dostupnost kamer. Hovor a přehrávání do reproduktoru u C201, C400 a AW300 čekají na potvrzení místní zvukové cesty. Výpis a přehrávání klipů z SD v přímém HA zůstávají otevřené.

## Dosavadní fyzické zkoušky

| Kamera a model účtu | Vybrané schopnosti podle výrobce | Fyzicky ověřeno v přímém HA | Hotovo v kódu, čeká na kameru | Chybí v přímém HA |
| --- | --- | --- | --- | --- |
| C701 · `chuangmi.camera.079ae2` | 4K, otáčení, obousměrný zvuk, noční vidění, detekce osob a koček nebo psů, tracking, clona, microSD. [Xiaomi C701](https://www.mi.com/global/product/xiaomi-smart-camera-c701/) | Živý obraz 3840 × 2160, směrový pohyb, JPEG, MP4. Přítomnost zvukové stopy a odtlumení jsou potvrzené. | Slyšitelný poslech, hovor, přehrávání do reproduktoru, nové místní senzory a nastavení. | Odběr vlastních událostí z kamery, tracking a SD klipy. |
| C201 · `xiaomi.camera.c201` | Otáčení, hovor, pohybové události, osoby, zvířata, SD a noční režim. [Xiaomi C201 FAQ](https://www.mi.com/global/support/faq/details/KA-600067/) | Historicky ověřený živý obraz, směrový pohyb, JPEG a MP4. Zvuk byl dekódovaný na testovací stanici. Dne 22. 11. prošlo čtení nastavení a SD přes Xiaomi účet. | Poslech na kartě HA, obnova po výpadku, nové místní senzory a nastavení. | Hovor, přehrávání do reproduktoru, odběr vlastních událostí z kamery, tracking a SD klipy. |
| C302 · `xiaomi.camera.c302n` | Obraz 2304 × 1296, otáčení a naklápění, Wi‑Fi 6 v pásmu 2,4 GHz a microSD. [Specifikace Xiaomi](https://www.mi.com/de/product/xiaomi-smart-camera-c302/) | Živý obraz v H.264 i HEVC, zvuk, JPEG, MP4, čtyři směry PTZ, hovor i přehrávání do kamery. V HA prošlo přepnutí nočního režimu, kontrolky, soukromí, nastavení detekce a režimu záznamu na SD. Uživatel potvrdil pohyb, osobu, svit kontrolky a zasunutí objektivu. Stav SD se čte místně. [Přejímka C302](HA-DIRECT-PILOT.md). | Zvíře v živém záběru, obnova po fyzickém výpadku a vznik nového klipu v obou režimech. | Odběr vlastních událostí pohybu z kamery, místní seznam a přehrávání klipů z SD. |
| C400 · `chuangmi.camera.039a04` | 2,5K, otáčení, noční vidění, obousměrný zvuk, detekce a sledování osob, microSD. [Xiaomi C400](https://www.mi.com/global/product/xiaomi-smart-camera-c400/) | Obraz 864 × 480 a 2560 × 1440, směrový pohyb, dekódovaný JPEG a MP4. U příjmu zvuku potvrzen Opus z kamery a AAC ve streamu HA při 2560 × 1440. | Poslech, zvuk u nižšího rozlišení, delší běh a obnova relace, nové místní senzory a nastavení. | Hovor, přehrávání do reproduktoru, odběr vlastních událostí z kamery, tracking a SD klipy. |
| Outdoor AW300 · `mxiang.camera.mod13` | Pevný záběr, obousměrný zvuk, detekce osob, zóny, reflektory, siréna, noční vidění a microSD. [Xiaomi AW300](https://www.mi.com/global/product/xiaomi-outdoor-camera-aw300/) | 22. 11. 2026 přímý živý obraz 2304 × 1296, dekódovaný JPEG a MP4 z akcí HA. Přímá sonda zachytila Opus společně s obrazem přes UDP. | Zvuk v HA, delší běh a obnova relace, nové místní senzory a nastavení. | Hovor, přehrávání do reproduktoru, odběr vlastních událostí z kamery a SD klipy. |

Mi 360° 1080p SE+ (`chuangmi.camera.026c02`) je od 24. 11. 2026 mimo [aktivní plán](HA-DIRECT-PLAN.md), protože kamera nefunguje. Dříve byl potvrzen živý obraz a přes gateway jeden krok doleva. Výsledek poslední přímé přejímky je níže.

## Opakovaná přejímka 23. 11. 2026

Testovací Windows host, Home Assistant `2026.10.4`, Xiaomi Camera Direct `0.3.5`, region `de`. Použity byly přímé entity. Verze firmwaru těchto zařízení v registru HA nebyly uvedeny.

| Kamera | Živé HLS přes HA | Snímek přes HA | Krátký záznam přes HA |
| --- | --- | --- | --- |
| C201 | Timeout, 0 snímků | Platný JPEG, 848 × 480 | Přeskočeno po timeoutu HLS |
| C400 | 40 dekódovaných snímků, 2560 × 1440 | Platný JPEG | Platný MP4, přibližně 21,7 s |
| Outdoor AW300 | 21 dekódovaných snímků, 2304 × 1296 | Platný JPEG | Platný MP4, přibližně 22,5 s |
| Mi 360 SE+ | Timeout, 0 snímků | HTTP 500 | Přeskočeno po timeoutu HLS |

Mediální sonda dekódovala snímky a začátek záznamů pomocí FFmpegu. Návratový kód sondy popisuje dokončení běhu, výsledky jednotlivých funkcí jsou v řádcích logu. [Výsledky médií](../.test-env/ha-native-win-py314/direct-camera-matrix-20261123-retry.log).

- **Dostupnost:** na hostiteli HA odpověděly na cílenou sondu CS2 C201, C400, AW300 i referenční C701. Mi 360 SE+ neodpověděla, přestože vybraná zdrojová adresa patřila do stejné podsítě. Sonda spuštěná předtím v omezeném prostředí vrátila pět timeoutů. Pro výběr kamer použij výsledek sondy z hostitele HA. Odpověď C201 potvrzuje průchod sondy, úspěšný HLS z ní neplyne. [Sonda z hostitele](../.test-env/ha-native-win-py314/camera-reachability-20261123-host.json).
- **Příjem zvuku:** FFmpeg z HA dekódoval 2 s zvuku C400. HLS z AW300 ani s povoleným příjmem nenabídl zvukovou stopu. Dříve zachycený Opus z AW300 je důkaz zvuku na vstupu integrace. C201 a Mi 360 se v tomto běhu kvůli chybě živého přenosu zvukově netestovaly. [Dekódování zvuku](../.test-env/ha-native-win-py314/direct-camera-audio-20261123-acceptance.log).
- **PTZ:** API má po čtyřech směrových tlačítkách pro C201, C400 a Mi 360. Při odečtu měla C400 všechna čtyři dostupná, C201 a Mi 360 čekaly na aktivní mediální relaci. Pohyb se znovu nespouštěl. V tabulce platí dřívější fyzické ověření C201 a C400 a historický krok Mi 360 přes gateway. AW300 je pevná a PTZ tlačítka nemá. [Odečet HA](../.test-env/ha-native-win-py314/direct-ha-states-20261123-acceptance.log).
- **Diagnostika C201:** pokus o čtení nočního režimu, kontrolky, detekce a SD přes Xiaomi účet tentokrát vrátil `AccountError`. Dřívější úspěšný odečet zůstává doložený. Diagnostické entity v běžícím Windows HA při kontrole nebyly nasazené. [Pokus o čtení](../.test-env/ha-native-win-py314/c201-cloud-diagnostics-20261123-acceptance.log) · [Předchozí výsledek](HA-DIRECT-PILOT.md#přesun-do-sítě-19216820-24--22-11-2026).
- **Izolovaná simulace HA:** pět ze šesti testů proběhlo bez selhání, včetně čtení diagnostických entit C201, obrazu a sdílené obnovy relace. Jediná chyba byla v testu obnovy hovoru C701 (`TalkbackError` při zahájení simulovaného hovoru). Celá sada skončila kódem 1. [Výstup testu](../.test-env/ha-native-win-py314/direct-ha-e2e-20261123-acceptance.log).

## Fyzické zakrytí objektivu

| Model | Co uvádí Xiaomi | Stav v Xiaomi Camera Direct |
| --- | --- | --- |
| C201 | Objektiv se při aktivaci fyzicky zasune do těla. [Xiaomi C201](https://www.mi.com/uk/support/faq/details/KA-600067/) | Přidáno volitelné čtení **Nastavení zapnutí kamery** přes Xiaomi účet. Poloha objektivu, vazba na režim soukromí a ovládání z HA čekají na fyzické ověření. |
| C701 | Fyzické zakrytí lze aktivovat z živého obrazu v Xiaomi Home. [Xiaomi C701](https://www.mi.com/global/support/faq/details/KA-608921/) | Ovládání a čtení režimu clony čekají na ověření. |
| C302 | Objektiv se zasune do těla kamery. [Xiaomi C302](https://www.mi.com/global/support/faq/details/KA-616066/) | Uživatel potvrdil zasunutí při zapnutí režimu soukromí z HA. [Přejímka C302](HA-DIRECT-PILOT.md#režim-soukromí-c302-f09). |
| C400 | Xiaomi popisuje režim spánku. [Xiaomi C400](https://www.mi.com/global/support/faq/details/KA-12475/) | Fyzická clona není doložená. |
| AW300 | Fyzická clona není potvrzená. | Funkce v HA zatím není dostupná. |

Diagnostická entita C201 je standardně vypnutá. Pokud je povolená, čte se v témže dotazu jako noční režim, kontrolka a SD. Chybějící nebo neplatná hodnota znamená `unavailable`. Zkouška F09 má porovnat hodnotu při záměrném zakrytí a odkrytí v Xiaomi Home se skutečnou polohou objektivu a dostupností obrazu, zvuku a záznamu.

Po přidání diagnostiky prošlo 10 testů Xiaomi účtu a 6 testů izolovaného HA. Test obnovy hovoru C701 teď používá stejnou čtecí metodu jako audio relace a ověřuje příjem snímku před zahájením hovoru i po obnovení spojení. Jde o simulaci. [Regresní log](../.test-env/ha-native-win-py314/f09-read-only-regression.log).

## Jak přidávat další kamery a funkce

- Kameru rozpoznanou v účtu zařadíme do inventáře i bez profilu přenosu. Po obnově inventáře se nová kamera zařadí automaticky. Výslovná vyřazení uživatele se zachovají. Chybějící profil se v HA zobrazí jako `model_profile_pending`.
- Každou funkci uváděnou pro konkrétní model ve specifikaci zařadíme do plánu. Zaznamenáme model z účtu, dostupnou revizi firmwaru, region, zdroj specifikace a požadovanou operaci. Funkce, ke které chybí podklad, zůstane k ověření.
- Jakmile je známá cesta v protokolu a máme implementaci, funkci nabídneme uživateli. Samotná specifikace výrobce nestačí k odeslání příkazu. Povolení funkce v integraci je samostatné od nastavení kamery, mikrofonu a režimu soukromí.
- K fyzicky ověřené funkci uložíme datum, firmware, region, použitý backend a verzi HA, výsledek a odkaz na log. Jednorázový síťový výpadek zaznamenáme jako překážku zkoušky. U detekce evidujeme zvlášť čtení nastavení a skutečnou událost v HA.

Izolovaný test HA potvrdil, že se nový model po obnově objeví s důvodem `model_profile_pending`, dříve vyřazená kamera se znovu nezařadí a původní kamera po návratu trasy zachová svoji entitu. [Výsledek testu](../.test-env/ha-native-win-py314/camera-catalog-ha-recheck.log).
