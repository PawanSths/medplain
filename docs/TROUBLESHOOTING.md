# Solving problems

Messages from setup and start appear in the PowerShell window. They do not contain names, report text or results, so they are safe to share when you ask for help.

## Setup

| What you see | What to do |
|---|---|
| "running scripts is disabled on this system" | Use the full command: `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` |
| "Python 3.12 was not found" | Run `winget install Python.Python.3.12`, then open a **new** PowerShell window. Newer versions such as 3.13 do not work, but can stay installed next to 3.12. |
| "Node.js was not found" or "is too old" | Run `winget install OpenJS.NodeJS.LTS` (or `winget upgrade OpenJS.NodeJS.LTS`), then open a new window. |
| "does not contain a working Python 3.12" | Delete the folder `backend\.venv` and run setup again. It holds only program parts, no reports. |
| "Installing the server parts did not finish" | Check your internet connection and free disk space, then run setup again. On a work network, a proxy may block pypi.org. |
| "Installing the page-building tools did not finish" | Stop MedPlain if it is running. Close editors that have the folder open. Run setup again. |

## Starting

| What you see | What to do |
|---|---|
| "MedPlain is not installed yet" | Run setup first. |
| "Port 8000 is used by another program" | Start with another port: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Port 8010` |
| "MedPlain is already running" | Use the browser page that opens. To restart, press Ctrl+C in the first window. |
| "MEDPLAIN_ENCRYPTION_KEY must be 32 bytes", or every page says "Something went wrong" after you edited `.env` | The key in `.env` is not valid. Restore the original key. If you never made one, remove the line and `MEDPLAIN_KEY_SOURCE=env`. |
| "This address is not allowed" | Open `http://127.0.0.1:8000` or `http://localhost:8000`. Other names are blocked on purpose. |
| "The user interface has not been built yet" | Run setup again. |
| The page cannot be reached | Check that the PowerShell window is still open and says "MedPlain is ready". |

## Reports

| What you see | What to do |
|---|---|
| "We could not read this report" | Use the original PDF from the laboratory. Remove a password from the file first. |
| Photos cannot be read | Look at **Settings, Reading photos (OCR)**. If it says it is not installed, run setup again. |
| Reading a photo takes long | This is normal on a small computer. It can take a minute for each page. Close other large programs. |
| Reading stops because it took too long | Upload fewer pages. You can also raise `MEDPLAIN_PROCESSING_TIMEOUT_S` in `.env`. |
| Results are missing or wrong | Correct them on the check page, or add them by hand. Handwriting and unusual tables are often read incorrectly. |
| "This item could not be unlocked" or "its key is not available" | The encryption key does not match. This happens when the file `store-id` is missing from the data folder, or when another Windows account or computer is used. Put the complete data folder back and sign in with the earlier account. If the key is gone, the stored copy cannot be recovered. Upload the original file again. |
| Privacy settings say files are not encrypted | MedPlain could not use Windows Credential Manager. Check in the Windows Services app that **Credential Manager** is not disabled, then restart MedPlain. Files stored before that stay unencrypted, so delete those reports and upload them again. |

## Health topics and medicines

| What you see | What to do |
|---|---|
| "could not be reached" | Check your internet connection. The dictionary and reports still work. |
| "Online medical sources are turned off" | Turn them on under **Settings, Privacy**. |
| "Too many lookups in a short time" | Wait one minute. The limit protects the free public services. |

## AI model

| What you see | What to do |
|---|---|
| "Blocked by local-only mode" | Online services stay off while **Local-only mode** is on. Turn it off under **Settings, Privacy** only if you accept sending text to that company. |
| "Not ready yet" | Add the missing model name, address or API key. |
| The connection test fails | For a model on your computer, check that its program is running and that the address ends in `/v1`. For an online service, check the key and your account there. |
| "The AI answer did not pass our checks" | This is a safety check. MedPlain shows its own answer instead. |

## Start again from nothing

This deletes every stored report. Stop MedPlain, delete the `data` folder, and start MedPlain again.
