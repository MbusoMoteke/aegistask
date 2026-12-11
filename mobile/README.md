# AegisTask mobile (Expo)

The phone app for AegisTask Phase 1. It uses the same backend as the web page.

- **Task list:** status, overdue flag, due date ("in 3 days" / "6 days ago") and time estimate. Pull down to refresh. It updates by itself while the agent is working.
- **New task:** title, details and a due date, with one-tap presets (Tonight, Tomorrow 09:00, In 3 days, Friday, Next week) or the phone's own date and time picker.
- **Task page:**
  - **Overview** tab: what the agent did, a "Start here" checklist (ticks saved on the phone), questions for you, tappable sources, regenerate with feedback, a version switcher and delete.
  - **Draft** tab: the full draft with tables and maths, rendered by the backend so it matches the web page. Links open in your phone's browser.
- **Settings:** the backend address (worked out automatically) with a **Test connection** button.

Built on Expo SDK 58 with Expo Router. Everything it uses is included in **Expo Go**, so you don't need Android Studio or Xcode.

---

## Run it on your phone

You need:
- **Node.js**, the current LTS version from https://nodejs.org. Check with `node -v`.
- the **Expo Go** app on your phone, from the Play Store or App Store
- your phone and computer on the **same Wi-Fi**. See *Campus Wi-Fi* below if you're at CPUT.

### 1. Start the backend so your phone can reach it

In the `aegistask` folder (with `.venv` activated):

```powershell
uvicorn app.main:app --host 0.0.0.0 --reload
```

`--host 0.0.0.0` is the important part. Without it, the server only accepts connections from your computer itself.

The first time, Windows may ask whether to allow Python on the network. Tick **Private networks** and click **Allow**.

### 2. Find your computer's IP address

```powershell
ipconfig
```

Under **Wireless LAN adapter Wi-Fi**, note the **IPv4 Address**, e.g. `192.168.1.20`.

**Check:** on your phone's browser, open `http://192.168.1.20:8000/health` (with your IP). You should see `{"status":"ok"}`. If you don't, fix this first using *Troubleshooting* below. The app can't work until this works.

### 3. Start the app

Open a **second** terminal:

```powershell
cd aegistask\mobile
npm install          # first time only, takes a few minutes
npx expo start
```

A QR code appears.
- **Android:** open Expo Go and tap **Scan QR code**.
- **iPhone:** open the Camera app, point it at the QR code and tap the banner.

The app guesses the backend address from the QR code, so it normally connects with no setup. If it shows a connection error, tap **Settings**, enter `http://<your-ip>:8000`, tap **Test connection**, then **Save**.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `/health` doesn't load on the phone | Make sure uvicorn was started with `--host 0.0.0.0`, both devices are on the same Wi-Fi, and the Windows Firewall allows Python on private networks. Check that the Wi-Fi network is set to **Private** in Windows settings. |
| QR scan says it can't connect to Metro | Same network problem, but for Expo's own server on port 8081. Try `npx expo start --tunnel`. Note that this only fixes loading the app: your phone still needs to reach port 8000 for the backend. |
| Works at home, not on campus | See below. |
| "Something went wrong" after updating files | Restart with `npx expo start --clear`. |

### Campus Wi-Fi (CPUT, eduroam and similar)

Campus networks usually block devices from talking to each other, so your phone can't reach your laptop even on the same Wi-Fi. The simplest workaround is to **turn on your phone's hotspot and connect your laptop to it**. Then run `ipconfig` again and use the new IPv4 address. Hotspot data use is small, because the agent's web searches run on OpenAI's side.

---

## Development

```bash
npm run typecheck    # tsc --noEmit
npm run lint         # expo lint
npx expo start --web # browser preview (uses an iframe for the draft and presets only for the due date)
```

Code layout:

```
src/
  app/                 screens (Expo Router: one file per route)
    _layout.tsx        stack navigator + settings provider
    index.tsx          task list
    new.tsx            new task (modal)
    task/[id].tsx      task page: Overview / Draft tabs
    settings.tsx       backend address + connection test
  components/          ui.tsx, DuePicker(.web).tsx, DocumentView(.web).tsx
  lib/                 api client, settings (AsyncStorage), types, formatting, polling
```

`.web.tsx` files are used by the browser preview in place of the native version.
