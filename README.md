![Apparat- & Kompressor-Helbredsvagt logo](assets/logo.png)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://hacs.xyz/)
[![CI](https://img.shields.io/github/actions/workflow/status/MRDonnii/apparat_helbred/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/MRDonnii/apparat_helbred/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/MRDonnii/apparat_helbred?include_prereleases&style=for-the-badge)](https://github.com/MRDonnii/apparat_helbred/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Integration-18BCF2.svg?style=for-the-badge&logo=home-assistant&logoColor=white)](https://www.home-assistant.io/)

# Apparat- & Kompressor-Helbredsvagt

**Apparat- & Kompressor-Helbredsvagt** er en 100 % lokal Home Assistant-integration (HACS), der overvåger husholdnings- og tekniske apparater via effektmåling (`W`), lærer deres normale cyklusmønster og advarer tidligt ved fejl.

---

## Hvad gør den & hvad bruges den til?

En kummefryser på klem, en defekt termostat i køleskabet eller en kompressor der er ved at stå af viser sig næsten altid i strømforbruget — længe før maden tør op eller sikringen går.

- **Lærer automatisk hvad der er normalt:** Registrerer tænd/sluk-cyklusser, duty cycle (%), typisk køretid/pausetid og dagligt kWh-forbrug pr. apparat.
- **Tidlig advarsel mod dyre fejl:** Slår alarm ved konstant drift (fx fryserlåge på klem), kortcykling (defekt startrelæ/kompressor) eller unormalt stilstand/strømsvigt.
- **Virker med almindelige smart-stik:** Alt hvad du behøver er en effektmåler i Watt (fx Zigbee/Wi-Fi smart plug eller Shelly).
- **Hvem er den til?** Alle der vil beskytte fryser, køleskab, varmepumpe, affugter eller poolpumpe mod dyre nedbrud og skjult strømspild.

## Tilhørende dashboard-kort

Integrationen har sit eget skræddersyede Lovelace-kort i kortpakken **[MRDonnii/ha-smart-home-cards](https://github.com/MRDonnii/ha-smart-home-cards)** (installeres nemt via HACS):

- **Dedikeret kort:** `custom:ha-apparat-helbred-card` — viser live-status, nøgletal og hurtige betjeningsknapper i et gennemført, mobilvenligt design.
- **Samlet hus-overblik (`custom:ha-hus-helbred-card`):** Indgår også som en del af det samlede sundheds- og driftsoverblik i `ha-smart-home-cards`, så du kan se husets tilstand på ét kort.

---

## Funktioner

- **Valgfrit antal apparater** via fuldt UI-drevet Config Flow og Options Flow (tilføj, redigér og fjern apparater når som helst).
- **Foruddefinerede profiler pr. apparattype:** `freezer` (fryser), `fridge` (køleskab), `heat_pump` (varmepumpe), `pool_pump` (poolpumpe) og `other` (andet apparat).
- **Løbende cyklusanalyse & persistens:** Registrerer tænd/sluk-cyklusser, duty cycle (%), gennemsnitlig køretid/pausetid og dagligt kWh-estimat. Al indlært data gemmes i Home Assistants `Store` hen over genstart.
- **4 typer fejl- og anomalidetektion:**
  1. **Kontinuerlig drift (`continuous_run`)** – fx dør på klem eller kompressor der ikke slår fra (over `max_continuous_run_minutes`).
  2. **Inaktiv for længe (`idle_too_long`)** – kompressor starter ikke eller apparat er dødt (under aktiv-tærskel i længere tid end `max_idle_hours`).
  3. **Stigende strømforbrug (`high_consumption`)** – rullende 7-dages gennemsnit overstiger indlært baseline med mere end konfigureret procent (fx +25 %).
  4. **Unormal spidseffekt (`high_power`)** – øjeblikkelig effekt over konfigureret `max_power_w`.
- **Notifikationer & stille-timer:** Understøtter både `persistent_notification` og valgfrie `notify.*`-services samt konfigurerbare stille-timer (inkl. hen over midnat, fx `22:00`–`07:00`).

---

## Installation (HACS)

1. Åbn **HACS** i Home Assistant.
2. Tilføj dette repository (`https://github.com/MRDonnii/apparat_helbred`) som et brugerdefineret repository af typen **Integration**.
3. Søg efter **Apparat- & Kompressor-Helbredsvagt** og installér.
4. Genstart Home Assistant.
5. Gå til **Indstillinger → Enheder og tjenester → Tilføj integration** og søg efter **Apparat- & Kompressor-Helbredsvagt**.

---

## Entiteter

### Globale entiteter

| Entitet | Type | Beskrivelse |
| --- | --- | --- |
| `binary_sensor.apparat_helbred_problem` | Binary sensor (`problem`) | `on` hvis mindst ét apparat har en aktiv anomali. Indeholder antal og liste af aktive alarmer i attributter. |
| `sensor.apparat_helbred_problemer` | Sensor | Antal apparater med aktiv anomali samt `active_alarms`-liste i attributter. |

### Pr. overvåget apparat

| Entitet | Type | Beskrivelse |
| --- | --- | --- |
| `sensor.<apparat>_status` | Sensor (`enum`) | `ok`, `learning`, `continuous_run`, `idle_too_long`, `high_consumption` eller `high_power`. |
| `sensor.<apparat>_duty_cycle` | Sensor (`%`) | Beregnet duty cycle samt gennemsnitlig køretid, pausetid og antal cyklusser i attributter. |
| `sensor.<apparat>_estimeret_dagsforbrug` | Sensor (`kWh`) | Estimeret kWh/døgn samt `rolling_7d_daily_kwh`, `baseline_daily_kwh` og `baseline_deviation_pct` i attributter. |
| `binary_sensor.<apparat>_anomali` | Binary sensor (`problem`) | `on` ved aktiv anomali for det pågældende apparat. |
| `button.<apparat>_nulstil_baseline` | Button | Nulstiller indlært baseline og starter en frisk indlæringsperiode. |

---

## Services

### `apparat_helbred.reset_baseline`
Nulstiller baseline og daglig energihistorik for ét bestemt apparat (eller alle apparater, hvis `appliance_id` udelades).

```yaml
service: apparat_helbred.reset_baseline
data:
  appliance_id: fryser_bryggers
```

### `apparat_helbred.snooze_appliance`
Sætter alarmer og notifikationer på pause for et apparat i et valgt antal minutter (standard: 60 min).

```yaml
service: apparat_helbred.snooze_appliance
data:
  appliance_id: fryser_bryggers
  duration_minutes: 120
```

---

## Licens

MIT — se [LICENSE](LICENSE).
