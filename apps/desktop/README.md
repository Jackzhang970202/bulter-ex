# KnowLens Desktop

Two desktop paths:

1. **Working now**: `python run_desktop.py` starts the server and opens the
   workbench in Chrome/Edge app mode (no browser chrome). It stops the server
   when the window closes.
2. **Native packaging (optional)**: this directory contains a Tauri 2 shell.
   Building it requires Rust + the Tauri CLI and a packaged Python sidecar
   (`run.py` plus `data/`). The Tauri window loads `http://127.0.0.1:8633/tasks`
   and starts the sidecar on setup.

```bash
# working launcher
python run_desktop.py

# native build (requires Rust / Tauri CLI)
cd apps/desktop/src-tauri
cargo tauri build
```
