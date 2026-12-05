# The SYNTHAX desktop app

## Run it
From the repository root, with the project's Python:

```powershell
$PY = "C:\Users\mukhe\AppData\Roaming\mamba\envs\.conda\python.exe"
& $PY -m synthax.app
```

It starts the live server on `127.0.0.1` (a free port) and opens a window titled SYNTHAX. Closing the window stops
the server.

Flags: `--port N` (a fixed port), `--no-window` (only serve; open the printed address yourself), `--fullscreen`.

## A real native window (once)
```powershell
& $PY -m pip install pywebview
```

pywebview is optional and not a project dependency. Without it the app opens a chromeless Edge or Chrome window
(`--app=URL`, its own temporary profile). It looks for the standard Windows install folders first, then `msedge`,
`google-chrome` and `chromium` on the PATH. With neither, it prints the address and serves until Ctrl+C.

## Troubleshooting
- "cannot listen on 127.0.0.1:N": that port is in use. Leave out `--port`, or pick another.
- The window does not open: run with `--no-window` and open the printed address in any browser.
- Settings (picture quality) are kept per address. With a free port they reset on each start; pass the same
  `--port` every time to keep them.
- Scenes and models come from `scenes/` and `models/` in the folder you start it from: start it from the repository
  root.
