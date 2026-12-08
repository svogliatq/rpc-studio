# Discord RPC Studio

## Download per Windows

**[Scarica RPC-Studio-Setup.exe (Ultima Versione)](https://github.com/svogliatq/rpc-studio/releases/latest/download/RPC-Studio-Setup.exe)**

> **Nota Windows SmartScreen**: trattandosi di un installer open-source privo di firma digitale a pagamento, Windows potrebbe mostrare un avviso al primo avvio. Clicca su **Ulteriori informazioni** → **Esegui comunque** per procedere con l'installazione.

---

Applicazione desktop leggera e moderna (Python + Flask + System Tray + `pypresence`) per gestire una **Discord Custom Rich Presence (RPC) ufficiale** tramite il Discord Developer Portal, senza usare user token o self-bot.

---

## Funzionalità principali

- **Connessione RPC ufficiale** tramite `pypresence` con `CLIENT_ID` configurabile da `.env` o direttamente dalla dashboard web.
- **Riconnessione automatica** se Discord viene chiuso e riaperto.
- **Editor completo Custom Activity**: `Details`, `State`, `Large Image` & `Small Image` con tooltip, timer (`trascorso` o `countdown`, persistente su file anche tra riavvii e cambi preset, con pulsante **Reset timer**) e fino a **2 pulsanti cliccabili**.
- **Galleria Immagini Locali (`assets_custom/`)**: carica e visualizza le tue immagini direttamente dalla dashboard per copiarne al volo la key o impostarle come Large/Small Image nell'anteprima live.
- **Preset JSON** pronti all'uso (`Chill`, `Night Mode`, `AFK`, `Custom`) attivabili con un click, modificabili ed espandibili.
- **Rotazione dinamica**: cambia automaticamente frasi/immagini oppure alterna i preset ogni X secondi.
- **Variabili dinamiche** nel testo: `{time}` (ora corrente), `{uptime}` (tempo di attività dell'app), `{day}` (giorno della settimana).
- **System Tray & Avvio automatico**: continua a funzionare in background nella barra delle applicazioni e può avviarsi automaticamente con Windows.

---

## Guida passo-passo: Discord Developer Portal

### 1. Crea l'applicazione gratuita
1. Vai su [Discord Developer Portal](https://discord.com/developers/applications) ed effettua l'accesso con il tuo account Discord.
2. Clicca su **New Application** in alto a destra.
3. Inserisci un nome (es. `Visual Studio Code`, `Chill Session`, `Custom Activity`) — **questo è il nome che apparirà su Discord dopo "Sta giocando a..."**.
4. Accetta i termini e clicca su **Create**.

### 2. Copia il Client ID
1. Nella pagina dell'app appena creata, apri la sezione **General Information** (è la schermata iniziale).
2. Individua il campo **Application ID** (o **Client ID**).
3. Clicca su **Copy**.
4. Incolla questo numero nella Dashboard di Discord RPC Studio (sezione *1. Connessione Discord Developer Portal*) oppure nel file `.env` alla voce `DISCORD_CLIENT_ID=...`.

### 3. Carica le immagini (Art Assets)
1. Nel menu laterale sinistro del Developer Portal, clicca su **Rich Presence** → **Art Assets**.
2. Clicca su **Add Image(s)** e carica le immagini che vuoi usare (consigliato almeno `512x512` px, formato PNG o JPG).
3. Assegna a ciascuna immagine un nome breve e senza spazi (es. `chill_cover`, `night_cover`, `afk_cover`, `status_online`).
4. Clicca su **Save Changes** in fondo alla pagina.
5. Usa esattamente quei nomi nei campi **Large Image Key** e **Small Image Key** dell'editor.

> **Nota importante per le immagini su Discord**: la cartella locale `assets_custom/` e la galleria nella dashboard servono per organizzare le immagini, vedere l'anteprima reale e copiare facilmente la **Key**. Affinché le immagini compaiano sul tuo profilo Discord tramite `pypresence`, devi caricarle anche in **Rich Presence → Art Assets** sul Discord Developer Portal usando **esattamente lo stesso Asset Key**, oppure incollare direttamente un **URL pubblico `https://` valido** nei campi `Large Image Key` / `Small Image Key`.
> Discord può impiegare 5–10 minuti prima di mostrare le immagini appena caricate negli Art Assets.

### 4. Timer Persistente e `{uptime}`
- Attivando **Timer persistente** nella dashboard, l'app salva `start_timestamp` in `config.json`.
- Il timer `trascorso` su Discord e la variabile `{uptime}` continuano a salire progressivamente per ore e giorni, anche cambiando preset o riavviando il PC/l'app.
- Premi **Reset timer** nella dashboard solo quando vuoi far ripartire il conteggio da zero.

---

## Installazione e Avvio (Windows)

### Requisiti
- **Discord Desktop** installato e avviato sul PC (la Rich Presence ufficiale funziona con il client desktop, non dal browser).

### Installazione consigliata (Eseguibile Standalone)
1. Scarica **`RPC-Studio-Setup.exe`** dalla sezione **[Releases](https://github.com/svogliatq/rpc-studio/releases/latest)** di GitHub (link diretto in cima a questa pagina).
2. Avvia l'installer e segui la procedura guidata — **non richiede Python né alcuna configurazione manuale**.
3. Al termine dell'installazione, apri **RPC Studio** dal menu Start o dal collegamento sul Desktop: la dashboard si aprirà automaticamente (su Windows è inclusa anche la finestra desktop nativa e gli aggiornamenti automatici in-app).

### Esecuzione in background e avvio con Windows
- Chiudendo la finestra dell'app, **RPC Studio resta attivo nella System Tray** (icona vicino all'orologio di Windows). Fai tasto destro sull'icona per riaprire la dashboard, mettere in pausa, riconnettere o uscire.
- Nella scheda **Sistema** puoi attivare l'**Avvio automatico con Windows**: all'accensione del PC verrà avviato direttamente `RPC Studio.exe --minimized` in silenzio nella System Tray.

---

## Sviluppo / Avvio da sorgenti

Se desideri modificare il codice sorgente o eseguire l'app manualmente da Python:

- **Avvio rapido**: fai doppio click su **`start.bat`** per creare automaticamente `.venv`, installare le dipendenze da `requirements.txt` e avviare la dashboard su `http://127.0.0.1:5055`.
- **Avvio manuale da terminale**:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```
