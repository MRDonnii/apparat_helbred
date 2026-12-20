![Apparat- & Kompressor-Helbredsvagt](assets/apparat-helbred-banner.svg)

# Apparat- & Kompressor-Helbredsvagt

En 100 % lokal og generisk Home Assistant HACS-integration, der overvåger husholdnings- og tekniske apparater via deres **watt-sensor (W)** og valgfri **energi-sensor (kWh)**.

Integrationen lærer automatisk hvert apparats normale kompressor- og driftsmønster (duty cycle, køretid, pausetid og dagligt forbrug) og advarer tidligt ved begyndende fejl — fx en fryserlåge på klem, en defekt kompressor, tilstøvet kondensator eller unormal spidseffekt.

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
