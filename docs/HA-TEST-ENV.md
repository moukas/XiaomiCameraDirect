# Lokální testovací Home Assistant

Provozní poznámky k nativní Windows instanci používané pro vývoj Xiaomi Camera Direct. Neobsahují přihlašovací údaje.

Přímé kamery otevři v [Xiaomi přímo → Kamery](http://127.0.0.1:56264/xiaomi-direct/kamery). V Codexu použij záložku s portem **56264**. Přehled na portu **56259** je jiná instance HA.

C302 má vlastní testovací záložku [Xiaomi přímo → C302](http://127.0.0.1:56264/xiaomi-direct/c302). Entita `camera.xiaomi_c302_direct` používá CS2/TCP s profilem 3 a v místním HA má zapnutý experimentální poslech a hovor. Karta začíná ztlumená a má čtyři směrové šipky pro krokový pohyb při živém přenosu. Deset diagnostických entit je povoleno na zařízení C302.

Pod obrazem C302 je lišta s ikonami **Pohyb**, **Osoba** a **Zvíře**, tlačítkem hovoru a ozubeným kolečkem **Nastavení kamery**. Ikony se zvýrazní při aktivním stavu příslušného binárního senzoru. Ozubené kolečko rozbalí kontrolku, soukromí, noční režim, přepínače AI detekce, stav a režim záznamu na SD, hlasitost a volbu mikrofonu. Po obnově exportu na jiné instanci nejdřív povol příslušné entity u zařízení C302.

Na záložce **Kamery** mají stejnou lištu C201, C701, C400 a AW300. Pod ozubeným kolečkem se zobrazují ovladače podle [profilu konkrétního modelu](HA-CAMERA-CAPABILITIES.md#rozšíření-ovládání-z-c302). Hovor mají na liště C302 a C701.

## Instance a spuštění

- Kořen prostředí: `.test-env/ha-native-win-py314/`
- Konfigurace HA: `.test-env/ha-native-win-py314/config/`
- Python prostředí: `.test-env/ha-native-win-py314/venv/`
- Spouštěcí příkaz z kořene projektu: `./scripts/start-native-direct-ha.ps1`. Nejprve ověří `http://127.0.0.1:56266/api/streams` a podle potřeby spustí místní go2rtc. Pak použije stávající HA, nebo ho spustí. Pro přímý panel není nutná Xiaomi Gateway.
- Nativní spouštěč v `.test-env/ha-native-win-py314/start-native-ha.ps1` volá tutéž kontrolu go2rtc i při samostatném startu. HA běží skrytě a zapisuje výstup do `native-stdout.log` a `native-stderr.log`. PID zapisuje do `native.pid`. go2rtc zapisuje do `media-tools/go2rtc-direct.log` a `media-tools/go2rtc-direct.err`.
- Úspěšná startovací kontrola očekává UI `200`, API `401` při neautentizovaném probe a JavaScriptové prostředky `200`. API `401` v tomto probe znamená, že server odpověděl a vyžaduje přihlášení.
- Před opětovným startem ověř, zda instance už běží. Zámek HA nemaž, dokud není ověřeno, že proces vlastnící konfiguraci skončil.

## Panel a přímá karta

- V testovací instanci otevři panel **Xiaomi přímo → Kamery**: `http://127.0.0.1:56264/xiaomi-direct/kamery`.
- `127.0.0.1` funguje jen na stejném počítači jako testovací HA. Port `56259` patří jiné/proxy instanci; cesta Xiaomi přímo tam není zaregistrovaná.
- C701 entita: `camera.xiaomi_c701_direct`.
- Resource v Lovelace: `/xiaomi-direct/xiaomi-direct-camera.js?v=<revize>`. Integrace při spuštění odvodí parametr `v` z prvních 16 znaků SHA-256 souboru karty. Pokud kartu nasazuješ do běžícího HA, aktualizuj tento parametr v prostředcích Lovelace a obnov stránku.
- Zdroj karty: `custom_components/xiaomi_direct_pilot/www/xiaomi-direct-camera.js`. Kopie nasazená v testovacím HA je pod `config/custom_components/xiaomi_direct_pilot/www/`.
- Karty používají `custom:webrtc-camera`; resource přehrávače je `/webrtc/webrtc-camera.js?v=v3.6.1`.
- V přímém panelu karty míří na entity `camera.*_direct`. WebRTC integrace v HA s nimi komunikuje přes lokální přehrávač go2rtc na portu `56266`. Opakované odmítnutí spojení na tento port znamená, že nedostupný je přehrávač na hostiteli HA. Pro nedostupnou kameru s běžícím go2rtc ověř adresu a trasu preflightem.
- Lokální kopie opraveného přímého panelu, registrace zdrojů, souboru karty a spouštěče je v `.test-env/ha-native-win-py314/checkpoints/2026-11-22-direct-panel/`. Kopie neobsahuje přihlašovací soubory. Aktuální spouštěč je v `scripts/`, takže změna zůstane dohledatelná v projektu.

### Obnova panelu ze souboru v Gitu

1. Spusť testovací HA výše uvedeným skriptem. Ověř registraci zdrojů karet `/xiaomi-direct/xiaomi-direct-camera.js` a `/webrtc/webrtc-camera.js` v Lovelace. Použij aktuální parametr verze registrovaný integrací.
2. V HA otevři panel **Xiaomi přímo** s cestou `xiaomi-direct` nebo ho vytvoř jako samostatný panel. V režimu úprav otevři editor surové konfigurace a vlož obsah [exportu Lovelace](examples/lovelace-xiaomi-direct.json). Export obsahuje přehled pěti kamer (`kamery`) a samostatnou záložku **C302** (`c302`) se směrovým ovládáním. Pokud se ID entit v obnovené instanci liší, uprav cíle karet i PTZ tlačítek podle registru HA.
3. V nastavení integrace **Xiaomi Camera Direct** zapni experimentální zvuk pro C201, C400, C701 a AW300, pokud obnovuješ zdejší testovací konfiguraci. Obnova Lovelace tyto volby integrace nenastaví.
4. Povol entity uvedené v konfiguraci karet a na záložce **Kamery** ověř lištu C201, C400, C701 a AW300. Na kartách se zvukovým profilem ověř ikonu reproduktoru v obraze a posuvník hlasitosti v nastavení. Pátá karta v uloženém exportu patří Mi 360 SE+, která je mimo fyzickou přejímku. Výsledky jsou v [matici schopností](HA-CAMERA-CAPABILITIES.md).

Export obsahuje pouze konfiguraci panelu. V kartě C302 pole `detection_indicators` určuje entity, popisky a ikony na liště. Pole `settings_entities` určuje běžné řádky entit HA pod ozubeným kolečkem. Uložení přihlašovacích údajů a místních registrů řeší samostatný zálohovací bod v `.test-env/`.

Pro vložení samotné C302 do existujícího panelu přidej ruční kartu a vlož [YAML příklad karty C302](examples/lovelace-c302-card.yaml). ID kamery, PTZ tlačítek, senzorů a nastavení uprav podle registru entit cílového HA.

## Fyzické zkoušky C701

Pro ověření dostupnosti jen C701 použij na hostiteli testovacího HA tuto sondu. Ostatní modely jsou odfiltrované před odesláním paketů.

```powershell
& .\.test-env\ha-native-win-py314\venv\Scripts\python.exe -B scripts/ha_camera_reachability.py --model chuangmi.camera.079ae2
```

Při timeoutu unicast sondy ověř běžnou streamovací cestu C701 v HA. Navázání skutečné relace může použít i broadcast.

Pokud se po přesunu mezi sítěmi liší adresa v účtu Xiaomi od uložené adresy HA, znovu načti položku **Xiaomi Camera Direct** v nastavení integrací. Tím se obnoví inventář a trasy při zachování entit. Vyčkej na zapsání inventáře a ověř konkrétní stream. U C701 tento postup 22. 11. obnovil přenos po změně adresy na `192.168.2.188`. [Záznam zkoušky](HA-DIRECT-PILOT.md).

## Ovládání zvuku podporovaných kamer

Ve zdejším účtu v regionu `de` mají **C201, C701, C400 a AW300** povolený příjem zvuku v nastavení Xiaomi Camera Direct. Každá karta používá jeden profil `mode: mse`, `media: video,audio`, `muted: true`, `ui: true`, bez seznamu `streams`. Vestavěná ikona reproduktoru WebRTC Camera je vpravo dole hned po načtení přehrávače. Jedním kliknutím zapneš nebo ztlumíš poslech. **Hlasitost poslechu** je pod ozubeným kolečkem. C701 navíc nabízí **Podrž pro mluvení** na liště. U C201, C400 a AW300 je `push_to_talk: false`. AW300 při zapnutém zvuku používá ověřenou cestu UDP.

Dne 23. 11. 2026 testovací panel zobrazil reproduktor na všech čtyřech zvukových kartách. Kliknutím na reproduktor C400 při živém obrazu v rozlišení 2560 px na šířku šlo přepnout ztlumení oběma směry. Slyšitelný poslech při této zkoušce nebyl ověřen.

Uložený panel s tímto profilem na čtyřech kamerách, jeho registrace zdroje a karta JS jsou v `.test-env/ha-native-win-py314/checkpoints/2026-11-22-supported-audio-aw300/`.

## Použití Codexu

Panel lze kontrolovat v in-app prohlížeči Codexu přes jeho otevřenou kartu Home Assistantu. Pro tuto kontrolu není potřeba spouštět Průzkumníka souborů ani otevírat systémový browser. Pokud stránka neodpovídá, nejprve ověř dostupnost portu `56264` a stav procesu podle výše uvedeného skriptu; samotná uložená Lovelace konfigurace nedokládá, že HA právě běží.
