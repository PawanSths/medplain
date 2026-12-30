# Installing MedPlain on Windows

MedPlain runs on your own computer. You install it once and then start it whenever you need it.

## What you need

| Needed | Details |
|---|---|
| Windows 10 or 11, 64-bit | About 2 GB of free disk space. 8 GB of memory or more is best for reading photos. |
| Python **3.12** | It must be 3.12. The included photo-reading (OCR) package does not support 3.13 or newer. |
| Node.js 22.12 or newer | Used only to build the pages during setup. |
| Internet connection | For setup, and later for searching health topics. Reading reports works offline. |

To install Python and Node.js, open **Windows PowerShell** from the Start menu and run:

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
```

Then close that window. A new window is needed before Windows finds the new programs.

## Install

1. Open the MedPlain folder in File Explorer. It is the folder that contains `README.md` and `scripts`.
2. Click the address bar, type `powershell` and press Enter.
3. Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Setup downloads the parts MedPlain needs and builds the pages. It can take several minutes. It ends with **Setup is complete**.

`-ExecutionPolicy Bypass` allows this one script to run. It does not change your Windows settings.

You can run setup again at any time, for example after an update. It does not touch your reports. Stop MedPlain first.

## Start and stop

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Your browser opens at <http://127.0.0.1:8000>. Keep the PowerShell window open while you use MedPlain. To stop, press **Ctrl+C** in that window.

| Option | Use |
|---|---|
| `-Port 8010` | Use another port when 8000 is taken |
| `-NoBrowser` | Do not open the browser |

## Check that it works

1. In MedPlain, open **Settings**. **Reading photos (OCR)** should say **Ready (rapidocr)**.
2. Open **Settings, Privacy**. It should say that your information is stored encrypted and that the key is in your operating system's credential store.

## Where your information is

Everything is in the `data` folder inside the MedPlain folder. The encryption key is separate, in Windows Credential Manager.

**Keep the data folder complete.** The key is kept for your Windows account and found through the file `store-id` in the data folder. You can move or rename the folder, but on another computer or account, or without that file, MedPlain cannot open the old reports. Keep your original report files.

## Optional: another OCR engine

You do not need this. To use Tesseract instead of the included engine, install it, copy `.env.example` to `.env`, and set:

```
MEDPLAIN_OCR_ENGINE=tesseract
```

If MedPlain does not find it, also set `MEDPLAIN_TESSERACT_CMD` to the full path of `tesseract.exe`. The Tesseract option has not been tested with a real Tesseract installation.

## Optional: an AI model

MedPlain works without one. To add one, open **Settings, AI model**. For a model on your own computer, install a program such as Ollama, download a model in it, and enter its address (for Ollama `http://localhost:11434/v1`) and the model name.

## Update

1. Stop MedPlain.
2. Replace the program files, but keep the `data` folder and your `.env` file.
3. Run setup again.

The database is updated when MedPlain starts.

## Remove MedPlain

1. To erase your information, open **Settings, Privacy** and choose **Delete all my data**.
2. Remove any AI key under **Settings, AI model**.
3. Stop MedPlain and delete the MedPlain folder.
4. Open **Credential Manager** in Windows, choose **Windows Credentials**, and remove the entries that contain `MedPlain`.

## For developers

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Dev    # adds test tools and a test browser
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1           # server on 8000, pages on http://127.0.0.1:5173
powershell -ExecutionPolicy Bypass -File scripts\test.ps1          # also: -Backend -Frontend -E2E -Live
```

The scripts are for Windows. On another system, create a Python 3.12 environment at `backend/.venv`, install `backend/requirements.txt`, run `npm ci` and `npm run build` in `frontend`, then run `python -m app` in `backend`. This has not been tested outside Docker.
