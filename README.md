# Refrigeration Calc

Kalkulator zapotrzebowania chłodu dla procesu zamrażania produktów spożywczych,
doboru zaworów dekompresyjnych oraz szybkiej wyceny robocizny.

**Aktualna wersja Android:** `1.5.18`

**Stan jakości:** testy automatyczne, statyczna kontrola Ruff i mypy,
minimalne pokrycie 50%, audyt `pip-audit`, Gitleaks, Dependency Review oraz
CodeQL dla Pythona i Javy. Podpisany AAB i biblioteki natywne przechodzą
kontrole ABI, uprawnień i wyrównania stron 16 KB. Workflow wydania publikuje
również weryfikowalne poświadczenie SLSA Provenance i dokładny CycloneDX SBOM;
opis procesu znajduje się w
[`docs/ANDROID_SUPPLY_CHAIN.md`](docs/ANDROID_SUPPLY_CHAIN.md).

> **⚠️ Oprogramowanie własnościowe / source-available.** Publiczne repozytorium
> nie jest projektem open source. Kod jest dostępny wyłącznie na warunkach
> [`LICENSE`](LICENSE), a wszystkie prawa do użycia w AI i text-and-data mining
> są wyraźnie zastrzeżone w [`AI_USAGE_POLICY`](AI_USAGE_POLICY). Warunki dla
> użytkowników oficjalnej aplikacji określa [`EULA`](EULA). Komponenty osób
> trzecich zachowują własne licencje opisane w
> [`THIRD_PARTY_NOTICES`](THIRD_PARTY_NOTICES).

Instrukcje budowania i testowania poniżej są dokumentacją techniczną dla
Autora i osób przez niego upoważnionych. Same w sobie nie udzielają prawa do
uruchamiania, kompilowania ani modyfikowania programu.

## Najważniejsze funkcje

- obliczanie mocy chłodniczej i mroźniczej dla produktów spożywczych,
- przycisk „Oblicz przykład” na pustej karcie „Chłodnicze” z darmowym
  obliczeniem dla 100 kg agrestu,
- lokalny zapis niedokończonych danych kalkulatora chłodniczego, również
  podczas edycji B. Po restarcie użytkownik sam uruchamia obliczenie,
- dobór liczby zaworów dekompresyjnych,
- kalkulator robocizny, dojazdów i kosztów organizacyjnych z interaktywnym
  wykresem struktury kosztów,
- prezentacja kosztów w PLN, EUR lub USD z kursami NBP i lokalnym cache
  do pracy bez połączenia,
- wyszukiwanie produktów, ostatnie wybory i własne produkty użytkownika,
- zlecenia offline z edycją wariantu B, porównaniem A/B i wspólnym PDF
  ([zadanie dla testerów](docs/TESTER_QUICKSTART_PL.md)),
- eksport i udostępnianie raportów PDF,
- dobrowolny, edytowalny szkic e-maila z wersją aplikacji i pytaniami
  o przebieg testu, bez automatycznej wysyłki,
- bezpośredni, dobrowolny skrót do karty aplikacji w Google Play, aby tester
  mógł skorzystać z prywatnej opinii dla dewelopera,
- skróty launchera otwierające bezpośrednio karty Chłodnicze, Zawory lub
  Robocizna po przytrzymaniu ikony aplikacji,
- polski i angielski interfejs, jasny/ciemny motyw oraz responsywny układ
  telefonu i tabletu, w tym skalowanie tekstu do 200% i tryb landscape,
- model Free/PRO, reklamy z nagrodą, Google Play Billing, UMP oraz dobrowolna
  telemetria Firebase.

## Struktura projektu

```
tpof/                  # pakiet źródłowy
├── core/              # czysta logika (działa też na Androidzie)
│   ├── models.py
│   ├── validators.py
│   ├── calculations.py
│   ├── data_loader.py
│   ├── formatters.py
│   └── pdf_report.py
├── labor/             # czysta logika kalkulatora robocizny
│   ├── models.py
│   ├── config.py
│   ├── validation.py
│   └── cost_calculator.py
└── desktop/           # warstwa Tkinter + ttkbootstrap
    ├── app.py
    └── paths.py
└── mobile/            # warstwa mobilna (KivyMD)
    ├── main.py        # cienki, opcjonalnie importowany launcher
    ├── app.py         # ShockerCalcApp, cykl życia Kivy i składanie widoku
    ├── app_controllers.py # niezależne od Kivy składanie stanu i kontrolerów
    ├── shell.py       # budowa nagłówka, nawigacji, stopki i miejsca na reklamę
    ├── form_interactions.py # podpowiedzi, walidacja i przewijanie nad klawiaturę
    ├── localization.py # stan języka i synchronizacja tekstów całej aplikacji
    ├── accessibility.py # opisy ekranów i komunikaty dla TalkBack
    ├── android_bridge.py # fasada PyJNIus: platforma, dostępność i udostępnianie
    ├── pdf_export.py  # generowanie, zapis i udostępnianie raportów PDF
    ├── dialogs/       # niezależne kontrolery dialogów
    ├── tabs/          # kontrolery zakładek chłodniczej, zaworów i robocizny
    │   ├── freezing.py          # koordynator zakładki chłodniczej
    │   ├── freezing_view.py     # konstrukcja widoku
    │   ├── freezing_products.py # wybór, wyszukiwanie i historia produktów
    │   ├── freezing_workflow.py # walidacja i uruchamianie obliczeń
    │   ├── freezing_results.py  # prezentacja i zerowanie wyników
    │   ├── freezing_presentation.py # motyw i responsywny układ
    │   ├── valves.py            # koordynator doboru zaworów
    │   ├── valves_view.py       # konstrukcja widoku zaworów
    │   ├── valves_workflow.py   # walidacja i obliczenia zaworów
    │   ├── labor.py             # koordynator robocizny
    │   ├── labor_view.py        # konstrukcja widoku robocizny
    │   ├── labor_workflow.py    # parsowanie, walidacja i obliczenia
    │   └── labor_results.py     # wyniki, wykres, legenda i dialog szczegółów
    ├── theme.py       # synchronizacja jasnego i ciemnego motywu
    ├── layout.py      # responsywny układ telefonu i tabletu
    ├── currency.py    # kursy NBP, cache i przeliczanie PLN/EUR/USD
    ├── entitlements.py# trial, freemium, tokeny za reklamy, moduły płatne
    ├── services/      # skróty, PRO, dostęp do modułów i opinie użytkownika
    ├── widgets/       # współdzielone widżety, w tym wykres kosztów
    ├── telemetry.py   # bezpieczny most Analytics/Crashlytics/Remote Config
    ├── user_data.py   # podpowiedzi i lokalne produkty użytkownika
    └── paths.py

android/src/.../       # natywna powłoka Android
├── RefrigerationCalcActivity.java
├── FirebaseTelemetryService.java
├── PrivacyConsentService.java
├── AdvertisingService.java
├── BillingService.java
├── FileShareService.java
├── FeedbackService.java
└── AppShortcutsService.java

assets/                # zasoby aplikacji
├── Table3.json        # baza produktów
├── fonts/             # DejaVuSans.ttf
├── images/            # zdjęcia produktów (.webp)
└── watermark.png      # znak wodny do PDF

tests/                 # testy logiki, UI i kontraktów natywnych
```

## Uruchomienie (desktop)

```powershell
# Instalacja zależności (jednorazowo)
python -m pip install -r requirements-desktop.txt

# Start aplikacji
python run.py
# albo
python -m tpof.desktop
```

## Testy

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Android / AdMob / PRO

Build mobilny używa natywnego banera AdMob przez `AdvertisingService`,
udostępniany aplikacji jako cienka fasada w `RefrigerationCalcActivity`.
W `debug` ładowane są testowe reklamy Google, a w `release` właściwe jednostki
— **osobne dla każdej zakładki** (rozdzielone raporty):

| Zakładka | Baner | Reklama z nagrodą |
|----------|-------|-------------------|
| Chłodnicze (zamrażanie) | `…/5599859341` | `…/1548239161` |
| Zawory dekompresyjne    | `…/6303778370` | `…/1060900411` |
| Robocizna               | `…/8198860699` | `…/7623346864` |

App ID: `ca-app-pub-7481054652344026~2716191071`. Jednostka reklamowa jest
przełączana w warstwie natywnej (`setActiveAdTab`) przy zmianie zakładki.

### Model dostępu (freemium)

Logika uprawnień jest w `tpof/mobile/entitlements.py` (w pełni testowana,
niezależna od UI):

- **Trial 1 dzień** — od pierwszego uruchomienia pełen dostęp do wszystkich
  produktów, kart i modułów płatnych.
- **Po triallu (wersja darmowa)** — 1 produkt z każdej listy za darmo;
  pozostałe są płatne (PRO) lub odblokowywane pojedynczo za reklamę.
- **Reklama z nagrodą = token** — obejrzenie pełnej reklamy daje 1 token =
  1 bezpłatne przeliczenie zablokowanego produktu / modułu. Limit
  **8 reklam/dobę** (przesuwne okno 24 h); cooldown konfigurowalny
  (`REWARD_AD_COOLDOWN_S`).

### PRO (`refrigeration_pro`)

Miesięczna subskrypcja Google Play Billing:

- typ produktu: subscription / auto-renewing,
- product ID w Play Console: `refrigeration_pro`,
- base plan ID: `monthly-499`,
- efekt aktywnej subskrypcji: usuwa reklamy, odblokowuje pełną listę produktów,
  eksport PDF oraz moduły PRO, w tym zawory dekompresyjne,
- cena: ustawiana w Google Play Console; przycisk pobiera jej lokalny,
  sformatowany zapis z `ProductDetails`, a przed odpowiedzią Billing pokazuje
  awaryjnie `9,99 zł/mies.`.

Legacy zakup jednorazowy `pro_no_ads` nadal jest rozpoznawany jako PRO, aby
nie odbierać dostępu użytkownikom/testom ze starego modelu.

Połączenie z Google Play, szczegóły produktów, uruchamianie zakupów,
acknowledge i synchronizacja uprawnień znajdują się w natywnym
`BillingService`. Activity udostępnia warstwie Python tylko cienkie delegaty,
a stan przycisku i odświeżanie zakupu obsługuje
`tpof/mobile/services/monetization.py`.
Reklamy nagradzane, transfer tokenów oraz jednorazowy zakup i blokadę modułu
zaworów obsługuje niezależny
`tpof/mobile/services/rewarded_access.py`. Oba kontrolery są testowane bez
Kivy i PyJNIus; `app_controllers.py` składa je z natywną aktywnością i
callbackami widoków, `app.py` zarządza cyklem życia Kivy i powłoką UI, a
`main.py` pozostaje cienkim launcherem.

### Moduł zaworów dekompresyjnych (`module_valves`)

Druga zakładka (dobór zaworów) jest **płatnym modułem jednorazowym**:

- product ID w Play Console: `module_valves` (one-time / non-consumable),
- dostęp: trial → za darmo; aktywne PRO → dostęp; trwały zakup
  `module_valves` → na stałe; reklama z nagrodą → 1 przeliczenie (token),
- gdy produkt nie jest jeszcze aktywny w Play Console, zakup pokazuje
  „niedostępny”, a ścieżka z reklamą działa normalnie.

### Zgoda na reklamy (Google UMP / RODO)

Przed inicjalizacją SDK reklam aplikacja uruchamia przepływ zgody **Google
User Messaging Platform**. Dla użytkowników z EOG/UK pokazywany jest formularz
zgody, a SDK reklam startuje dopiero gdy `canRequestAds()` zwróci `true`.
Wynikowy manifest usuwa również automatyczny `MobileAdsInitProvider`, dlatego
SDK reklam nie może ominąć tej bramki podczas startu procesu aplikacji.
Przycisk „tarcza" w pasku górnym pozwala później zmienić zgodę
(`showPrivacyOptionsForm`). Komunikat o zgodzie trzeba jeszcze skonfigurować
w panelu **AdMob → Prywatność i komunikaty** oraz uzupełnić deklaracje danych
w Play Console.

### Firebase (dobrowolna telemetria)

Build obsługuje Google Analytics for Firebase, Crashlytics i Remote Config.
Integracja jest aktywowana tylko wtedy, gdy CI otrzyma poprawny
`google-services.json`, a samo zbieranie danych jest domyślnie wyłączone do
czasu zgody użytkownika. Wynikowy manifest usuwa `FirebaseInitProvider`, więc
przed zgodą nie powstaje `FirebaseApp` ani identyfikator instalacji. Cofnięcie
zgody wyłącza kolekcję, czyści dane lokalne i zleca usunięcie FID. Zdarzenia
opisują użycie funkcji; nie zawierają wartości obliczeń, nazw własnych
produktów ani treści PDF. Identyfikator reklamowy jest wyłączony dla Analytics.

Workflow debug może opcjonalnie przekazać APK testerom przez Firebase App
Distribution. Pełna konfiguracja sekretów, Remote Config i zmian wymaganych w
Play Console jest opisana w [`docs/FIREBASE_SETUP.md`](docs/FIREBASE_SETUP.md).

### Warstwa wizualna Android

Przy zimnym starcie system pokazuje zatwierdzony emblemat Refrigeration Calc,
a następnie natywne intro Java trwające 4,6 sekundy. W szerokim pierścieniu
22 płatki lecą promieniście z różnymi prędkościami i rosną wraz z pozornym
zbliżaniem się do użytkownika. Trzy wolniejsze komety obiegają emblemat po
niewidocznych, przesuniętych orbitach 8-kątnych. Główny interfejs zachowuje
lekki gradient i wolno poruszające się refleksy. Animacje nie wymagają Lottie
ani dodatkowych zależności i respektują systemowe ograniczenie ruchu.

### Artefakty diagnostyczne Google Play

[Workflow wydania](.github/workflows/android-release.yml) domyślnie włącza R8.
Przy uruchomieniu ręcznym odpowiada za to opcja `technical_diagnostics`.
Przy wysłaniu tagu `v*` diagnostyka jest zawsze włączona.

Artefakt `refrigerationcalc-android-diagnostics-<numer>` zawiera `mapping.txt`
z R8, oddzielny plik `native-debug-symbols.zip`, raport pokrycia bibliotek
`native-symbol-coverage.json` oraz `build-evidence.json` z numerem kompilacji
i sumami kontrolnymi. Do danego AAB używaj tylko plików z tej samej kompilacji.

## Plany rozwoju

- Po testach wizualnych rozwazyc wariant splash Lottie przygotowany w After
  Effects: skladanie platka z krysztalkow i bardziej organiczny slad mrozu.
  Warunki wdrozenia: maks. 2 s, maly plik animacji, brak regresji czasu startu
  oraz zachowanie obecnej animacji natywnej jako lekkiego fallbacku.
- Kafelkowy ekran glowny dla kolejnych kalkulatorow i modulow.
- Kolejna płatna karta funkcyjna: izolacja (`module_insulation`) jako
  niezależny produkt IAP.
- Dalsze testy zamknięte i publikacja w Google Play.

## Licencja

Copyright © 2026 Sebastian Milczarek. Wszelkie prawa zastrzeżone.

To repozytorium jest **własnościowe** i udostępnione publicznie wyłącznie
w celach poglądowych (portfolio / wgląd w kod). Bez uprzedniej pisemnej zgody
autora **zabronione** jest m.in.: kopiowanie, uruchamianie, modyfikowanie,
rozpowszechnianie, publikowanie, tworzenie utworów zależnych oraz komercyjne
lub niekomercyjne wykorzystanie kodu, zasobów i danych (w tym `Table3.json`,
grafik i ikon). Pełny tekst w pliku [`LICENSE`](LICENSE).
