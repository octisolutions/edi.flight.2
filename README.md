# EDI FlightBoard + Squawk Watch — TV apps

This project builds **two Fire TV apps**:
- **EDI FlightBoard**: live local traffic board (`web/`), download `releases/latest/download/EDI-FlightBoard.apk`
- **Squawk Watch**: worldwide 7700 / 7600 / 7500 emergency tracker (`squawk-web/`), download `releases/latest/download/SquawkWatch.apk`
- **Volt Watch**: live British electricity grid (`grid-web/`), download `releases/latest/download/VoltWatch.apk`

## Volt Watch
Map and lists of cable flows to Europe and Ireland, generation by fuel, frequency, NESO boundary forecasts, station schedules and NGED substation loads. Remote: arrows move, OK opens detail, Back closes. No API keys. Data: Elexon, NESO, Sheffield Solar, National Grid Electricity Distribution.

## Squawk Watch
Polls the whole world for emergency squawks (one request every 2.5 s, cycling 7700 → 7600 → 7500). While nothing new is happening a globe spins with a radar sweep; a new squawk triggers an alert sound, a banner, and the globe flies in and zooms to the aircraft. Every event is logged in the history list on the left (kept between restarts). Press OK on any entry for the info panel:
- **Reason**: the transponder's own emergency type (medical, minimum fuel, no radio, unlawful interference) when the crew sets it, plus what the flight path shows (rapid descent, turning back, diverting, circling).
- **Aircraft / airline / route**: type, registration, logo, origin → destination (adsbdb).
- **News**: Google News headlines matched on the flight number from the last 3 days.

Remote: ▲▼ choose · OK details · ◀ settings (codes on/off, airlines only, sound, auto-zoom, data source, clear history) · Back to the globe.
Map: Natural Earth (public domain) via world-atlas.

---

# EDI FlightBoard — TV app

Live flights around Edinburgh on your TV. A big "nearest aircraft" card shows callsign, airline, route (e.g. LGW → EDI with **ARRIVING** / **DEPARTED** tags), altitude, climb/descent, speed, distance and aircraft type. Below it is a departures-board list of what's in range, and on the right a live radar with the EDI runway, aircraft coloured by altitude and moving smoothly between updates.

![preview](preview-tv.png)

**Remote:** ◀ ▶ previous/next flight · ▲ ▼ zoom the radius (5–40 nm) · **OK** settings (location, radius, max altitude, ground traffic) · **Back** close/exit

**Settings → Airport:** 36 UK airports (press OK for the full list). Each shows its main runway on the radar and tags ARRIVING/DEPARTED for that airport. Edinburgh also has *Watch from* spots: City Centre, Corstorphine (EH12) and South Queensferry. Add more in `AIRPORTS` / `SPOTS` near the top of `web/index.html`.

**Squawk 7700 alerts:** every 15 s the app checks for any aircraft in UK airspace squawking 7700 (general emergency). When one appears, the screen goes red, the radar re-centres on that aircraft and it stays locked on until the squawk clears. Press **Back** to dismiss it. Settings → *7700 alerts*: Whole UK / Nearby only / Off.

```
web/index.html          ← the whole app (shared by every platform)
android/                ← Fire TV / Android TV wrapper (WebView + native networking)
.github/workflows/      ← builds the APK on GitHub for you
tizen/                  ← Samsung TV packaging (config.xml, icon, build script)
proxy/                  ← optional CORS relay (Samsung / browser only)
```

---

## 🔥 Fire TV Stick (recommended — easiest)

**Tip:** if your Fire Stick is plugged into the Samsung, this route gets the app onto the Samsung too.

### 1. Get the APK built (once, ~5 minutes, no software to install)
1. Create a free GitHub account if you don't have one, then make a **new repository** (e.g. `edi-flightboard`).
   *Public* makes step 3 simplest. Private works too; see the alternatives in step 3.
2. Upload **everything in this folder**, including the hidden `.github` folder. The easiest ways are GitHub Desktop, or
   `git init && git add . && git commit -m init && git push` from a terminal.
3. Open the repo's **Actions** tab. "Build Fire TV / Android TV APK" runs automatically (about 3–4 minutes).
   When it goes green, your APK lives at:
   `https://github.com/<you>/<repo>/releases/latest/download/EDI-FlightBoard.apk`

Every time you change `web/index.html` and push, a new APK is built. It installs over the old one, and your settings are kept.

### 2. Allow sideloading on the Fire Stick
1. **Settings → My Fire TV → About** → click your device name **7 times** to unlock Developer Options.
2. **Settings → My Fire TV → Developer Options → Install unknown apps** → turn on **Downloader**.
3. Install **Downloader** (by AFTVnews) from the Amazon Appstore.

### 3. Install
- **Public repo:** open Downloader and type the release URL above → **Install** → **Open**.
  Tip: shorten the URL first (e.g. with bit.ly) so it's quicker to type with the remote.
- **Private repo:** download the APK from the Actions run on your phone or PC, then either
  - use the **Send Files to TV** app (on both the phone and the Fire TV), or
  - turn on **ADB debugging** in Developer Options and from a PC run
    `adb connect <fire-stick-ip>:5555` then `adb install -r EDI-FlightBoard.apk`

The app appears under **Apps & Channels**. Hold OK on it → **Move** to pin it to the home row.

### Prefer Android Studio?
Open the `android/` folder in Android Studio → **Build → Build APK(s)**. The same signing key is used.

---

## 📺 Samsung TV (native Tizen app — fiddly)

Samsung only allows sideloading through its developer tools, and each TV needs a certificate tied to that TV. Budget an hour.

1. **Data relay:** adsb.lol doesn't send CORS headers, so the TV's web engine will block direct requests.
   Deploy `proxy/cloudflare-worker.js` as a free Cloudflare Worker (instructions are at the top of the file), then set
   `CORS_PROXY` near the top of `web/index.html` to `"https://<your-worker>.workers.dev/?url="`.
2. **Developer mode on the TV:** open **Apps**, press **1 2 3 4 5** on the remote → Developer mode **On** → enter your PC's IP address → restart the TV.
3. On your PC, install **Tizen Studio**. In Package Manager, add **Extension SDK → TV Extensions** and **Samsung Certificate Extension**.
4. In **Certificate Manager**, create a **Samsung** certificate profile (sign in with your Samsung account). Make sure the TV is connected in Device Manager so its ID is included.
5. Run `tizen/build-wgt.sh <profile-name> <tv-ip>`. It packages and installs the app. It then appears under **Apps** on the TV.

Older Samsung models are supported: the app avoids modern-only CSS and JavaScript.

---

## Data & caveats
- **Positions:** adsb.lol (free, community-fed ADS-B), refreshed every 10 s, with api.airplanes.live as a fallback.
- **Routes and airlines:** adsbdb.com, cached per callsign. ADS-B itself doesn't broadcast origin or destination, so routes are crowd-sourced and occasionally wrong or missing.
- **Burn-in protection:** the whole layout shifts by a few pixels every 2 minutes.
- **The signing key** (`android/app/sideload.keystore`) is only for your personal sideloaded builds. If the repo is public, anyone could build an "update" signed with it. That's harmless unless they can get it onto your TV, but you can move the key into GitHub Secrets if you'd rather.
