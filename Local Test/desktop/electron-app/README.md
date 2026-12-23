# Screen Activity Tracker (Electron + React + TypeScript)

This app uses Electron for the desktop runtime and screen capture, and React
with TypeScript for its user interface. The backend must be running separately
at `http://127.0.0.1:8000`.

From this directory:

```powershell
npm install
npm run dev
```

Create an account from the sign-in screen. During a focus session, Electron
captures and uploads the primary display immediately and then every 10 seconds.
New accounts have the `user` role. Admins see an additional Admin workspace with
searchable users, activity filters, and screenshot previews. Users can upload
or remove their own profile picture in Settings; regular accounts remain
limited to their own activity and screenshots.

Build the Windows NSIS installer when ready:

```powershell
npm run package:win
```
