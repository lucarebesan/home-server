# ECM Engine (motore di apprendimento del clima)

Ultima verifica: 2026-12-01 21:21 (analisi assestamento sonda esterna e criterio live; nessuna modifica al server).

## Scopo

Servizio Python nel container `ecm-engine` sul server. Misura quanto consuma e quanto scalda o raffresca ogni combinazione di Nilan CompactP e Toshiba (codici E della numerazione di HA), per scegliere la più economica. Propone ed esegue brevi prove tramite l'automazione `09 - ECM MANUALE`. Fase 1: non comanda il clima, salvo le prove.

Sorgente, spec e piani: `sorgenti/ecm-engine/` in questo repository (`docs/specs/`, `docs/plans/`, `docs/gateway/`), fonte di verità. Importato l'8/11 con `git subtree` insieme ai 43 commit del vecchio repository locale. `.venv/`, `data/` e `data_gw/` restano fuori da git (`.gitignore` della cartella).

## Funzionamento

- Ogni 60 s legge da HA (una richiesta `POST /api/template`) e salva un campione in `~/ecm-engine/data/engine.db` (SQLite, conservazione 400 giorni). Dal 09/11 salva anche temperatura del bollitore alto/basso (`t11`, `t12`) e marcatore della prova ACS indiretta (`acs_heat_test`); per i campioni precedenti queste colonne restano vuote. Potenza CP/SPLIT, aria immessa, zone e temperatura esterna erano già registrate. **Dal 09/11 16:56 (commit `70ff339`):** T1 dopo EGWK e T4 dopo lo scambiatore passivo (`t1`, `t4`), bypass apre/chiude e serranda (`bypass_apre`, `bypass_chiude`, `serranda`, 0/1) e i termometri MIJA di soggiorno, studio, matrimoniale, Ale, Leo e bagno (`t_<stanza>`, `bat_<stanza>`, `age_<stanza>` = secondi dall'ultima lettura ricevuta, `ok_<stanza>` = valido come nel package HA: valore e batteria numerici, batteria ≥ 10%; l'età è registrata ma non entra nella validità), più `u_bagno`. Chiavi stanza: `sogg`, `studio`, `matr`, `ale`, `leo`, `bagno`. L'età ha la grana del ciclo di pubblicazione di ble_monitor (il 09/11 tutte le stanze avevano la stessa età).
- Le due temperature del bollitore sono salvate in **ogni** campione, con il codice della combinazione CP/SPLIT quando classificabile: valgono anche per CP HEAT V3 + SPLIT HEAT V1 e per il normale riscaldamento, non soltanto per le prove marcate `acs_heat_test`. Per il nuovo calcolo della resa ACS e i suoi filtri vedere la sezione dedicata più sotto. La tabella `samples` conserva una riga per timestamp: i nuovi minuti si aggiungono, mentre import o riparazioni dello stesso minuto possono sostituire quella riga (`INSERT OR REPLACE`). Le colonne che il datalogger non conosce (`t11`, `t12`, `acs_heat_test`, `acs_source_ok` e le colonne aria/termometri, elenco `LIVE_ONLY_COLS` in `store.py`) vengono conservate da `gw_repair` e da `gw_import --replace-before`: una colonna aggiunta al campionamento dal vivo va inserita anche in quell'elenco.
- Ogni 15 minuti ricalcola l'apprendimento (circa 3,5 s su 180 mila campioni) e aggiorna le entità.
- **Dal deploy del 10/11 alle 14:04:** `power_learner.py`
  apprende i W di CP e SPLIT separatamente dai campioni corretti per ACS e
  temperatura esterna. Raggruppa ogni macchina secondo il proprio stato:
  cambiare velocità CP non azzera l'assestamento dello SPLIT, e viceversa.
  Per ciascun gruppo scarta i primi 5 minuti dai calcoli e richiede almeno
  10 minuti utili; i campioni di avvio restano nel database. La tabella
  `dettaglio` contiene tutte le combinazioni della stagione, incluse quelle
  senza periodi termici: W diretti quando la coppia è stata misurata, oppure
  W stimati sommando i componenti nella stessa fascia esterna. Se manca un
  componente, W resta vuoto. La stima per somma non attribuisce la resa
  termica della coppia né modifica il ranking per costo, che usa ancora
  periodi misurati. `origine_W`, `W_stimati`, `minuti_cp`, `minuti_split` e
  `criterio_affidabilita` rendono esplicita la provenienza e il significato
  dell'indice. La prova reale del 10/11 nella fascia 10–15 °C dà 26 W
  disponibili su 30 righe; mancano le quattro coppie con CP OFF V4.
  Backup pre-deploy: `~/ecm-engine/data/engine_pre_power_20261110.db`
  (`quick_check: ok`). Commit installato `647296d`; 218 test superati nella
  copia temporanea prima del deploy. Nessuna modifica allo schema SQLite.
- Pubblica in HA via MQTT discovery: `sensor.ecm_engine_*` (stato, in breve, migliore caldo/freddo, apprendimento, prova proposta, prova in corso, ultime prove, da misurare, dettaglio, avvisi), `binary_sensor.ecm_engine_prova_avviabile`, `button.ecm_engine_avvia_prova`, `switch.ecm_engine_prove_automatiche`.
- Le entità sono mostrate nella tab "Apprendimento" della dashboard ECM v2.
- "Da misurare" (`sensor.ecm_engine_da_misurare`) elenca **tutte** le combinazioni della stagione (inverno 28, estate 49; V1 esclusa) in tre sezioni, attributo `sezione` di ogni riga: "Provabili adesso" (nell'ordine in cui il motore le proporrebbe), "Non provabili adesso" (con `motivo`), "Già misurate" (100%). Lo stato è il numero di combinazioni ancora da misurare. Di notte (fuori `input_datetime.nilan_mattina`–`nilan_serale`, oggi 08:30–20:30) le prove con Nilan V4 o Toshiba velocità alta non si possono fare: finiscono in "Non provabili adesso". Le etichette dicono "caldo alta", non "alto".
- `apprendimento_caldo`/`apprendimento_freddo` (%) contano tutte le combinazioni della stagione, giorno o notte (fino all'08/11 la percentuale cambiava tra giorno e notte).
- **Resistenza ACS (dall'8/11):** il minuto resta valido con la combinazione dell'aria (motivo `resistenza ACS` come marcatore). Il segmenter (`correct_acs`) toglie la resistenza dal contatore Nilan: base = consumo dei 10 minuti vicini senza resistenza, separata per compressore acceso/spento; resistenza dell'episodio = mediana dell'eccesso (≈ 1310–1370 W misurati); copre anche i 3 minuti di ritardo del contatore. Verificato su E4 il 05/11: 1840 W → circa 470 W, come prima della resistenza. L'ACS col compressore (`cp_stato ACS`) resta esclusa.
- Per stimare la resa ACS della **sola resistenza**, usare incremento del bollitore alto/basso, durata e potenza aggiuntiva: aria immessa e temperatura esterna, pur presenti nel campione globale per il clima, non sono variabili della resa della resistenza. Nelle prove **CP HEAT** registrarle invece per valutare aria portata in casa ed efficienza della CP.
- **Stati tenuti 3 minuti:** se un sensore di stato (Nilan o Toshiba) è `unavailable`, il motore usa l'ultimo valore noto fino a 180 s (`hold_states`), così un buco di lettura non spezza la misura.
- **Temperatura esterna:** la sonda "aria esterna prima EGWK" sta nel condotto della Compact e con la Compact ferma legge aria ferma (audit storico: in media +2,2 °C, fino a +5 °C). Nelle statistiche (`fix_text` nel segmenter) vale dopo 10 minuti di ventilazione continua; negli altri minuti si usa l'interpolazione tra la lettura buona prima e quella dopo (entro 12 ore), oppure l'ultima buona per al più 6 ore, altrimenti il valore grezzo. Nell'audit storico circa il 30% dei minuti risultava stimato, con una correzione mediana di −1,7 °C. Per la fascia attuale il motore usa `sensor.ecm_temperatura_esterna_affidabile`, con ripiego sulla sonda grezza. Al controllo del 01/12 il package HA conserva la lettura dopo 10 minuti di ventilazione oppure quella acquisita dalla `07`; la `07` implementa un campionamento preventivo invernale V2 CP HEAT quando serve un dato recente (età oltre 60 minuti). Criterio effettivo e limiti nella sezione seguente: non equivale ancora alla verifica richiesta di un intero minuto stabile. La decisione del 09/11 richiedeva anche acquisizione in COOL/sola ventilazione secondo le condizioni: non attribuire quei rami al sistema senza una verifica specifica.
- Le statistiche sono per **fascia di temperatura esterna** (<5, 5–10, 10–15, 15–20, …): "Da misurare" e "Dettaglio" mostrano la fascia attuale. Esempio: le prove E90 del 06/11 e dell'08/11 (Compact ferma, sonda a 15,3 °C) dopo la correzione della temperatura contano in 10–15.
- Token HA in `~/.config/ecm/ha_token` (montato in sola lettura nel container). Mosquitto locale senza autenticazione.

## Assestamento della sonda esterna: audit 01/12 21:21

Analisi in sola lettura di `samples` negli ultimi sette giorni, limitata ai
timestamp recenti indicizzati. Identificati 17 avvii di ventilazione dai codici
fisici, preceduti da almeno 20 campioni al minuto a ventilazione ferma, senza
buchi oltre 90 secondi e seguiti da almeno 16 campioni ventilati. Gli avvii con
classificazione mancante non sono inclusi; non è il censimento di tutti gli avvii.

Come riferimento retrospettivo si usa la mediana delle letture fra il minuto
10 e il 15. In 14 avvii questa finestra ha escursione non superiore a 0,4 °C.
La prima variazione fra due letture successive entro 0,2 °C compare dopo
2–3 minuti (mediana 2), ma può precedere ulteriori discese. Il primo minuto
di una sequenza di tre valori entro ±0,2 °C dal riferimento successivo è
confermato dopo 2–10 minuti, mediana 3,5. Indicazione pratica: spesso circa
3–5 minuti, con casi di 8–10; tempi dal primo campione ventilato, con circa
un minuto di incertezza sull'avvio fisico. Variazioni meteorologiche vere
possono contribuire ai casi più lenti. Non c'è un termometro esterno
indipendente come riferimento assoluto: questi sono tempi di assestamento,
non una validazione dell'accuratezza della sonda.

Esempi: il 29/11 alle 07:01 la sequenza iniziale è 3,4 → 1,9 → 1,7 → 1,2 °C:
il primo salto di soli 0,2 °C non esclude altri 0,5 °C al minuto seguente.
Il 30/11 alle 23:57 parte da 3,7 °C e scende a 2,7/2,2/2,1 °C nei primi
tre minuti successivi; la lettura iniziale non era ancora assestata.

**Limite del controllo live verificato:** `campione_stabile_inv` nella `07`
richiede almeno un minuto dall'inizio e differenza ≤0,2 °C dall'helper
`ecm_ricambio_campionamento_text_precedente`. L'helper viene aggiornato a ogni
esecuzione durante il campionamento, anche su trigger più ravvicinati del
minuto: non prova che l'intero ultimo minuto sia stato stabile. Inoltre al
timeout di 20 minuti salva comunque la lettura numerica. Il package esterno
accetta tale campione o la normale lettura dopo 10 minuti. Restano da definire
e implementare una vera finestra temporale di stabilità e la qualità del dato
in timeout; non modificati controlli, criteri o macchine durante questo audit.

## Prove

- Partono dal pulsante oppure, se l'interruttore "Prove automatiche" è acceso (spento di default), da sole tra le 10 e le 17, al massimo 3 al giorno, con 60 minuti tra una e l'altra.
- Condizioni di avvio: 09 in AUTO, Free Cooling spento, nessun ciclo ACS, SOC ≥ 40% oppure FV ≥ consumo, **00-NILAN WRITE accesa**, temperature delle zone compatibili. Per le prove di caldo la zona più calda deve restare sotto la soglia ESTATE − 1 °C (oggi 23,5 °C).
- Il motore riporta 09 in AUTO se: una zona supera la soglia ESTATE − 0,5 °C, il SOC scende sotto il 25% senza sole, WRITE si spegne, mancano dati per 5 minuti, oppure la prova supera la durata di 3 minuti. Al ritorno in AUTO la 09 riaccende solo le automazioni ECM che erano accese prima della prova (salvate in `input_text.ecm_manuale_automazioni_da_ripristinare`, dal commit HA `183c35a`).
- Senza WRITE accesa gli helper cambiano ma le macchine no: le prove sarebbero inutili e sospenderebbero il ricambio aria, per questo il motore le blocca.

### Sessione diretta temporanea, autorizzata il 14/11

`scripts/thermal_session.py` è un programma separato dal motore. Non accendere `09`
o “Prove automatiche” per usarlo: il ramo WRITE isolato non realizza quel manuale
(verifica del 13/11 nel diario). Il programma scrive con il servizio esistente
`shell_command.nilan_write`, senza creare automazioni HA o riavviare container.

- Copia eseguita sul server: `/home/home/thermal_session.py`; sessione iniziale:
  `/home/home/ecm-tests/20261114-toshiba-cp/`. `session.json` descrive fase,
  scadenza, stato iniziale e ripristino; prima dell'avvio esiste solo `waiting.json`.
  `events.jsonl` conserva dati e cambi fase. **Questa prova esterna non appare nel
  sensore “Prova in corso” del motore:** la fase corrente è nelle notifiche
  persistenti HA e nel file di sessione.
- Avvio entro 45 minuti con batteria **>40%**, FV almeno pari al carico e macchine
  già in modo HEAT; Toshiba può essere già acceso. Se la CP è accesa, si aspetta che il compressore abbia lavorato almeno
  15 minuti prima di isolarla. Nessuna automazione è sospesa durante l'attesa.
- Otto fasi da 40 minuti: CP OFF + SPLIT V2, poi V1; CP HEAT V2 + SPLIT V1/V2/V3;
  CP HEAT V3 + SPLIT V3/V2/V1. Setpoint tecnico Toshiba 29 °C; CP aria 17 °C nelle
  prove solo Split e 23,5 °C in quelle combinate. I minuti transitori restano
  registrati; non garantire 35 minuti utili senza analizzare le conferme fisiche.
- Al via sospende soltanto i writer trovati accesi: WRITE, `10`, `05`, `06`, `07`,
  minimo ACS CP V2 e vecchia sessione ACS 09 novembre. Restano attivi raccolta,
  apprendimento e guardia ACS caldo. La resistenza è sospesa abbassando il suo
  setpoint a 38 °C; il valore iniziale è salvato per il ripristino.
- Controllo ogni minuto. **Stop a SOC ≤40%, oppure FV sotto il carico per almeno
  due minuti**: non riparte da sola quando torna il sole. Stop anche ai limiti
  termici (minimo fra 23,5 °C e massimo configurato delle zone; bollitore 60 °C),
  temperature mancanti persistenti, intervento manuale o mancata conferma dei
  comandi. Registrare la causa e riprendere un altro giorno con una nuova
  sessione e il piano delle fasi mancanti, senza duplicare quelle completate.
- Ripristina setpoint iniziali e solo le automazioni inizialmente accese, WRITE
  per ultima. Ogni fase viene inserita nel database ECM **già chiusa** e associata
  ai soli campioni validi del codice fisico atteso: nessun test aperto attiva la
  supervisione concorrente del motore. Le prove concluse/interrotte appariranno
  quindi nello storico del motore. Il DB sul server è **root:root 0644**:
  `home` non può scriverlo direttamente. Il salvataggio usa `docker exec`
  nel container `ecm-engine` e la sua `DB_PATH`, senza cambiare i permessi.
  La transazione è idempotente e non riassegna campioni di altre combinazioni.
  Il risultato di fase è salvato anche nel JSON locale prima della scrittura SQL.
- Per riprendere senza rifare le prove completate, usare una **nuova cartella** e
  `--start-phase N` (numerazione del piano originale, 1–8). Il 14/11 alle 13:27:54
  è partita la ripresa `--start-phase 2` in
  `/home/home/ecm-tests/20261114-toshiba-cp-ripresa/`: prima V1/E70, poi le sei coppie.
  V2 della prima sessione è stata recuperata nello storico come test 1, con i soli
  campioni originali della finestra effettiva, senza ripeterla.
- **Esito verificato il 14/11 alle 16:15:** nessuna prova diretta rimasta attiva.
  V2 e V1 completate (39 campioni validi ciascuna). Prima coppia CP HEAT V2 +
  SPLIT HEAT V1 interrotta dopo 9 minuti per FV sotto il carico per due minuti;
  ripristino riuscito alle 14:16:58 e righe cron temporanee rimosse. Per riprendere
  le sei coppie usare una nuova sessione `--combined --start-phase 3`: il tratto
  parziale della prima coppia non sostituisce la prova da 40 minuti. Apprendimento
  passivo ECM e automazioni ACS continuano con la gestione ordinaria.
- Il processo è avviato separato dalla sessione SSH; una riga **temporanea** del
  crontab di `home` invoca `watch SESSION` ogni minuto. La guardia verifica PID,
  comando, boot e scadenza massima e ripristina se il processo termina. Si
  cancella dal cron dopo un ripristino riuscito, conservando tutte le altre righe.
  Non usare un servizio systemd **utente** senza Linger: `home` ha `Linger=no` e
  il primo tentativo si è chiuso con SSH prima di qualsiasi comando fisico.
- Verifica ripetibile, senza azionare hardware:
  `THERMAL_SESSION_SOURCE=/home/home/thermal_session.py python3 /tmp/test_thermal_session.py -v`.
  I cinque test verificano stop batteria, stop FV, attesa senza sospendere
  automazioni, ripresa senza ripetere V2 e registrazione idempotente dei soli
  campioni validi della combinazione prevista. Verificare anche l'accesso SQL
  reale nel container: i test su un DB temporaneo non provano i permessi di quello
  di produzione.

Prima di interrompere a mano, leggere il PID in `worker.json` e verificarne il
comando in `/proc/PID/cmdline`; inviare SIGTERM al processo, poi verificare
`restored: true` e gli stati reali. La guardia cron resta disponibile in caso di
errore. Non avviare due sessioni: il lock globale impedisce prove concorrenti.

## Campagna automatica consumi, autorizzata il 14/11

Luca ha autorizzato esplicitamente l'avvio senza chiedergli di partire, tutte
le sei coppie a seguire e le riprese automatiche più tardi o un altro giorno.
Ha escluso la prova invernale di sola ventilazione V4. Questo aggiorna la
precedente indicazione di riprendere le prove solo un altro giorno.

- Controller: `sorgenti/ecm-engine/scripts/thermal_campaign.py`, distribuito come
  `/home/home/thermal_campaign.py`, con il runner `/home/home/thermal_session.py`.
  Campagna: `/home/home/ecm-tests/consumi-auto-6/campaign.json`. `completed`
  conserva le combinazioni acquisite, `active` la cartella del tentativo corrente;
  ogni tentativo ha snapshot, eventi, risultati e ripristino propri. Stato
  iniziale verificato: **attesa, 0/6 acquisite**, nessun test avviato al setup.
  **Avanzamento al 25/11:** acquisite 4/6: E74 il 16/11, E75/E85 il 20/11,
  E95 il 24/11, tutte da 30 minuti. Restano E84/E94. Nessun tentativo attivo,
  cron presente e aggiornato ogni minuto; attesa per SOC 15% e FV insufficiente.
  Gli arresti dei quattro tentativi risultano energetici, non errori del controller.
- Piano nell'ordine: **E74** CP HEAT V2 + SPLIT V1; **E75** CP HEAT V3 + SPLIT V1;
  **E85** CP HEAT V3 + SPLIT V2; **E95** CP HEAT V3 + SPLIT V3;
  **E84** CP HEAT V2 + SPLIT V2; **E94** CP HEAT V2 + SPLIT V3.
  Solo HEAT, nessuna prova di ventilazione a freddo. I test Toshiba soli già
  completati il 14/11 restano il riferimento e non vengono ripetuti.
- Obiettivo **30 minuti consecutivi**, tolleranza esplicitamente concordata
  **28 minuti** per un arresto energetico/termico. Sotto 28 minuti la combinazione
  rimane da fare e al prossimo avvio riparte da zero; i dati parziali restano.
  Richiesti almeno 90% di campioni elettrici presenti e 10 campioni con codice
  fisico atteso e macchine effettivamente in funzione. Errori di dati/comandi o
  interventi manuali non rendono completa una prova solo per il tempo trascorso.
  `phase_results` espone durata, copertura e `accepted`; le accettate a 28–29
  minuti sono etichettate anche nello storico come completate con tolleranza.
- Una sola riga cron di `home`, tag `ECM_CONSUMPTION_d065ffe3f37e`, esegue `tick`
  ogni minuto. Le partenze sono nella finestra **09:00–16:00 Europe/Rome**;
  il controller continua a sorvegliare/ripristinare una prova già partita fuori
  da tale finestra. Il server lavora senza chat o PC dell'utente aperti.
- Prima dell'avvio: condizioni buone stabili per almeno **5 minuti**, SOC >40%,
  dati energia e sorgente gateway riportati da non più di 180 s, raccolta ECM
  recente (ultimo campione entro 120 s), stagione INVERNO, AUTO, niente altre prove,
  WRITE e `10` attive. Le automazioni spente a mano non vengono riaccese per
  l'avvio. Restano il minimo di 15 minuti CP già accesa, i limiti bollitore e un
  margine iniziale di 0,5 °C sotto il massimo delle zone (comunque ≤23,5 °C).
- Il FV deve coprire sia il carico attuale sia quello previsto per la prova:
  base casa = carico − CP − SPLIT, limite inferiore zero; richiesta prudente
  base + **2400 W** per le macchine + **300 W** di margine. Sono valori di
  avvio, non consumi dichiarati delle combinazioni. La freschezza CP/SPLIT usa
  `sensor.nilan_batch`: l'età di un template temperatura invariato non dimostra
  che la sua lettura sia vecchia.
- In prova restano gli arresti SOC ≤40%, FV sotto il carico per 120 s, limiti
  termici e guardie già documentate. Le pause native del compressore vengono
  registrate; non si forza il suo riavvio. Alla sospensione si ripristina la
  gestione ordinaria, si attende almeno **15 minuti**, poi si richiedono di nuovo
  5 minuti di condizioni stabili. Le combinazioni già acquisite vengono escluse
  dal nuovo piano, anche se i risultati completati non sono contigui.
- Il controller usa anche la guardia del runner per recuperare un processo morto
  o scaduto. Un intervento manuale o un errore inatteso sospende la campagna da
  verificare; gli stop energetici/termici ammettono la ripresa automatica.
  Dopo tutte e sei le acquisizioni si disabilita e rimuove la propria riga cron.
  Progressi e motivi di stop sono nelle notifiche persistenti HA e nei file.
- Verifica: **11 test** mirati passati sul server (6 runner + 5 controller), inclusi
  soglie 20/28/29 minuti, dati insufficienti, nessuna ventilazione V4, cinque minuti
  prima del dispatch, ordine delle sei coppie, checkpoint non contigui, ripresa
  energetica e rispetto delle automazioni/manovre manuali. Query in sola lettura
  sul DB reale verificata; non sono stati alterati permessi né riavviati container.

Per fermare le future partenze porre `enabled=false` nel JSON; se c'è un tentativo
attivo, fermarne anche il PID verificato come nella procedura del runner e
controllare `restored=true`. Il cron viene rimosso dal controller alla chiusura.

## Confronto automatico una tantum Toshiba V2/V3: recupero 20,0–20,5 °C

Autorizzato da Luca il 19/11. Sorgente `scripts/toshiba_recupero.py`, copia
`/home/home/toshiba_recupero_20261119.py`, stato e risultati in
`/home/home/ecm-tests/toshiba-recupero-20261119/stato.json`. Cron di `home`
taggato `ECM_TOSHIBA_RECUPERO_20261119` dalle 08:00 alle 17:59, una riga
rimossa dopo due risultati validi o alla scadenza di sette giorni.
**Verifica 25/11:** stato `attesa`, nessun risultato e nessun tentativo;
motivo corrente `heating=off (atteso on)`. Scadenza verificata nel file:
**26/11/2026 17:31:47 Europe/Rome**. Rivedere la fattibilità del protocollo
prima della scadenza: non assumere che il confronto V2/V3 sia già stato svolto.

- Attende un recupero già in corso in INVERNO/AUTO e fascia GIORNO, con zona
  giorno 19,90–20,00 °C, setpoint effettivo e richiesto entrambi a 22,5 °C,
  sole sopra l'orizzonte, FV almeno pari al carico e SOC >40%. La partenza richiede
  oltre due ore di fascia GIORNO residua. La seconda prova richiede esterno
  iniziale entro 1 °C dalla prima e altezza del sole entro 10°.
- Usa il lock condiviso della campagna consumi. Durante la prova rinnova
  soltanto il timer di permanenza e chiede la velocità. Il timer è ripristinato
  se è ancora quello della prova e, se il processo si interrompe, scade in
  15 minuti. Il limite della sessione in corso è due ore. ACS e ricambio
  restano operativi: se la Compact P esce da OFF per ventilatore, compressore
  o resistenza, la prova viene scartata. Anche cambio setpoint, comandi
  concorrenti e dati mancanti invalidano la finestra.
- Misura minuti e kWh tra le due soglie sulla media a 10 minuti della zona
  giorno, interpolando il passaggio e integrando la potenza Toshiba
  campionata ogni 30 secondi. Il confronto segnala V3 favorevole se supera la
  V2 in tempo di più di un campione e consuma meno energia. Verificare
  comparabilità ed esito prima di modificare il decisore: la prova non
  scrive il suo codice né impone V3 per tutte le condizioni.
- Per annullare le future partenze rimuovere soltanto la riga del tag.
  Un tentativo attivo termina ai limiti di prova anche senza la riga cron.
  `--check` valuta i requisiti senza inviare comandi alle macchine.

## Dati caricati

- Campioni live dal 07/11/2026 19:49.
- Storico dal recorder di HA (31/10–07/11).
- Storico del datalogger del gateway Higeco (04/07–31/10), con zone ricavate dalle statistiche orarie di HA dal 27/08 e da T10 prima. Dettagli in `sorgenti/ecm-engine/docs/gateway/import_mapping.md`.
- 08/11: riparati con `gw_repair` 4548 campioni scartati (stati illeggibili o resistenza ACS) usando gli stati del datalogger e le misure già salvate. Risultato: validi da 169 040 a 171 184, minuti utili nei periodi da 141 281 a 144 364. Non recuperabili: 04–05/07 (lo Split nel datalogger parte dal 05/07 alle 09:11).
- 08/11: consumo Compact dello storico da datalogger (fino al 31/10 21:00, dove il contatore era registrato solo ogni 10 minuti) ricalcolato con `gw_repair --energia-cp` dalla differenza del contatore di energia importata (risoluzione 1 Wh): 167 533 campioni (differenza media +1,7 W, p90 68 W, dove il compressore ciclava) e 1331 minuti "dato mancante p_cp" recuperati. Periodi da 2354 a 2223 (più lunghi), minuti utili da 144 364 a 147 057.
- Backup del database: `~/engine_pre_replace.db` (sostituzione precedente) `~/ecm-engine/data/engine_pre_repair_20261108.db` (prima della riparazione dell'8/11) e `~/ecm-engine/data/engine_pre_energia_20261108.db` (prima dei consumi da kWh). Da cancellare quando non servono più.

## Gestione

```sh
# primo uso su una macchina nuova (il venv non è nel repository)
cd sorgenti/ecm-engine && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
# deploy: vedi "Installare una nuova versione sul server" qui sotto
# stato e log
ssh home@192.168.1.100 'docker ps --filter name=ecm-engine; docker logs --tail 20 ecm-engine'
# fermare
ssh home@192.168.1.100 'cd ~/ecm-engine && docker compose down'
```

## Installare una nuova versione sul server

Il sorgente in questo repository è la fonte di verità; sul server `~/ecm-engine` è solo
la copia che `deploy.sh` sincronizza (non è un repository git). Riavviare il container
richiede l'ok di Luca (vedi `AGENTS.md`).

1. **Allineare il repository**, dalla radice: `git fetch && git status`, poi
   `git pull --ff-only`. `deploy.sh` copia la cartella così com'è, comprese eventuali
   modifiche non committate: se `git status` ne mostra in `sorgenti/ecm-engine`, chiarire
   di chi sono prima di procedere. Annotare il commit che si installa
   (`git log --oneline -1 -- sorgenti/ecm-engine`) e quello installato prima (dal diario),
   per poter tornare indietro.
2. **Leggere cosa cambia**: `git log --oneline <installato>..HEAD -- sorgenti/ecm-engine`
   e il diario del giorno. Fare attenzione alle modifiche dello schema di `samples` in
   `store.py`: sono aggiunte di colonne (`ALTER TABLE`) e restano anche tornando indietro.
3. **Test in locale**: `cd sorgenti/ecm-engine && .venv/bin/pytest -q` (al primo uso
   creare il venv, vedi sopra). Se un test fallisce ci si ferma.
4. **Backup coerente del database**, senza fermare il motore:
   ```sh
   ssh home@192.168.1.100 'docker exec ecm-engine python3 -c "import sqlite3; s=sqlite3.connect(\"/data/engine.db\"); d=sqlite3.connect(\"/data/engine_pre_<motivo>_<aaaammgg>.db\"); s.backup(d); d.close(); print(s.execute(\"pragma quick_check\").fetchone())"'
   ```
   Deve stampare `('ok',)`. Il file si trova poi in `~/ecm-engine/data/` sul server.
5. **Installare**, con l'ok di Luca: `./deploy.sh` da `sorgenti/ecm-engine`. Lo script
   rilancia i test, sincronizza i file (esclusi `data`, `.env`, `.venv`), ricostruisce
   l'immagine e ricrea **solo** il container `ecm-engine`, poi mostra le ultime righe di log.
6. **Verificare**: sezione "Verifica" più sotto, più quanto indicato nel diario per quella
   versione. Il primo apprendimento parte all'avvio: nel log cercare la riga
   `apprendimento: … in N s`.
7. **Registrare** nel diario: commit installato, ora, nome del backup ed esito delle verifiche.

**Tornare indietro**, dalla radice del repository: riportare la cartella alla versione
precedente con `git checkout <commit precedente> -- sorgenti/ecm-engine`, lanciare
`./deploy.sh`, poi rimettere il repository com'era con `git checkout HEAD -- sorgenti/ecm-engine`.
Le colonne aggiunte al database restano e il codice precedente le ignora. Il backup serve
solo se una versione ha rovinato i dati: fermare il container, sostituire `data/engine.db`
con il backup e riavviare.

## Riparare campioni dal datalogger

Quando HA ha perso letture di stato (minuti `cp non classificato` / `toshiba non classificato`) o le regole di classificazione cambiano:

1. Scaricare dal datalogger Compact P (2001969) e Split (2002144) per il periodo, con la sessione admin aperta a mano nel browser (vedi `gateway-higeco.md`). Salvare in `sorgenti/ecm-engine/data_gw/` come lista di `{dev, s, e, body}`.
2. Backup del DB nel container (`sqlite3` `backup` verso `/data/engine_pre_<motivo>.db`).
3. Copiare i file nel container e lanciare a secco: `docker exec -w /tmp/gwrep -e PYTHONPATH=/app ecm-engine python3 -m ecm_engine.gw_repair <file>...` (opzioni `--from`/`--to`). Mostra quanti campioni cambierebbero e come.
4. Se il riepilogo torna, ripetere con `--apply`, poi `docker restart ecm-engine` per ricalcolare subito (oppure attendere il ricalcolo dei 15 minuti).
5. Consumo Compact dai kWh: aggiungere i file del Misuratore Compact (`dev_2002794.json`) e l'opzione `--energia-cp` (con `--to` al confine dei dati da datalogger). Tocca solo i campioni il cui `p_cp` coincide con la potenza registrata dal datalogger.
6. Prima, provarlo su una copia locale del DB con `DB_PATH=<copia> .venv/bin/python -m ecm_engine.gw_repair ...`.

## Verifica

- `sensor.ecm_engine_stato` = `online`.
- `docker logs ecm-engine` senza `Traceback`; riga di log con la durata dell'apprendimento.
- Campioni recenti in `engine.db` (l'ultimo ha meno di 2 minuti).

## Decisore in ombra: ambiente invernale (dal 11/11, non ancora installato)

Codice in `sorgenti/ecm-engine/ecm_engine/decisore/`, spec
`docs/specs/2026-11-11-decisore-ombra-ambiente-inverno.md`. È il passo 1 del decisore ECM
unico: ogni minuto ricalcola la decisione della `10` (Toshiba spento o HEAT V1–V3, motivo),
la confronta con lo stato reale Toshiba e registra divergenze e metriche. **Non chiama
servizi HA e non scrive helper**; un suo errore non interrompe campionamento e prove.

- Pipeline pura `decidi(contesto, appresi, stato) -> piano`: domanda (matrice soglie,
  latch di recupero, accumulo, massimo), candidati E0/E70/E80/E90 con risorse dichiarate,
  vincoli rigidi (notte ≤ V2, massimo, permanenza 15 minuti dallo stato reale), energia
  applicata a ogni candidato, punteggio a livelli. Il piano porta già `seq` e
  `valido_fino` (lease 180 s) per il contratto futuro con HA.
- Parità di stato: se gli helper di recupero/accumulo della `10` sono leggibili, il
  decisore parte dai loro valori (`fonte_stato = ha`), altrimenti dai propri latch. I
  latch sono `ecm_inverno_recupero_zona_giorno` e `_zona_notte`;
  `ecm_inverno_recupero_minimo_attivo` è solo il loro OR aggregato, non un terzo latch.
- Per evitare differenze d'ingresso, l'ombra legge direttamente gli stessi sensori della
  `10`: fascia climatica attiva, medie zona a 10 minuti e trend separati 20/30/60.
- Una divergenza conta dopo 3 cicli consecutivi. Non confrontabile con stagione diversa
  da INVERNO, `09` non in AUTO, prova in corso, `10` spenta, Toshiba in modo diverso.
- Persistenza: tabella `ombra` in `engine.db` (una riga al minuto, conservazione come i
  campioni), stato in `settings.decisore_stato` (JSON versionato).
- Entità: `sensor.ecm_engine_ombra_ambiente` (`concorde`/`divergente`/`non
  confrontabile`, attributi solo ai cambi) e `sensor.ecm_engine_ombra_metriche` (minuti
  divergenti oggi; attributi: minuti confrontabili, minuti sotto soglia per zona, kWh
  Toshiba, kWh rete, cambi di velocità reali), aggiornato ogni 15 minuti.

**Verifica live del 11/11, in sola lettura:** i parametri precedentemente marcati
`DA VERIFICARE` sono stati allineati. Accumulo diurno: avvio con consenso stabile di
carica disponibile o batteria piena e senza prelievo stabile; mantenimento con SOC >15%,
rete ≤300 W, scarica ≤250 W, FV sopra il consumo base e senza prelievo stabile. Non c'è
margine di avvio sotto il massimo. Di notte la `10` assume Toshiba acceso per tutta la
notte residua; se il profilo base casa non ha copertura 100% usa il consumo base attuale
costante. W di ripiego V1/V2/V3: 1000/1100/1270 W. Il ranking usa prima
`migliore_caldo` se restituisce E70/E80/E90 anche se da confermare, altrimenti la tabella
con `da_confermare=false` e affidabilità almeno 0,4. La `10` imposta il setpoint Toshiba
a 29 °C all'avvio; un setpoint dinamico resta una proposta, non implementata.

**Scelte intenzionalmente diverse dalla `10`:** l'ombra misura la permanenza dal cambio
reale Toshiba, mentre la `10` usa l'ora dell'ultima scelta comandata; il limite V2
notturno è rigido nell'ombra e l'energia è valutata per ogni candidato. Queste differenze
sono parte dell'architettura approvata e vanno interpretate come tali nel confronto.

Prima del deploy resta necessario l'ok esplicito di Luca e Mattia. Suite locale del
11/11: **262 test superati**. Poi eseguire deploy e verifiche come sopra.

**Verifica dopo il deploy:** `sensor.ecm_engine_ombra_ambiente` presente e aggiornato,
righe nuove in `ombra`, nessun `decisore in ombra fallito` nel log, nessuna chiamata di
servizio nuova nel logbook HA.

## Apprendimento ACS per combinazione (09/11)

Implementato in `ecm_engine/acs_learner.py`, pubblicazione MQTT nel sensore
`sensor.ecm_engine_resa_acs`. La versione ACSe corrente è attiva dal 09/11 alle
22:52 (commit `ebd047a`), dopo consenso di Luca al riavvio del solo ecm-engine.
Usa CP HEAT V1–V4 da funzionamento normale e prove. L'identità ACSe dipende solo
dalla velocità CP: lo stato dello SPLIT non spezza né distingue la misura, ma resta
registrato nell'attributo `split_contesto`. Ogni riga riporta fascia iniziale del
bollitore basso (5 °C), pendenza netta mediana in °C/h, osservazioni, minuti,
origine prova/normale, potenze CP/SPLIT separate e dispersione delle rese. Non è
un COP e non misura un contributo causale dello SPLIT all'acqua.

Richiede dati numerici, CP in HEAT con compressore acceso e resistenza spenta;
il nuovo marcatore persistente `acs_source_ok` è calcolato prima di recuperare
eventuali stati vecchi. Campioni precedenti privi del marcatore restano esclusi.
Dopo l'avvio o un cambio di velocità CP scarta al massimo i primi 5 campioni e usa
i 15 successivi come finestra completa. Se il tratto termina prima, almeno 5 campioni
successivi all'avvio producono comunque una stima `provvisoria`; non scompaiono dalla
dashboard. Un cambio dello SPLIT a velocità CP invariata non interrompe ACSe. Buchi,
dati invalidi e variazioni rapide del bollitore (calo >0,3 °C/min circa o salto >2 °C
per campione) chiudono o scartano il tratto secondo la sua validità. Conserva rese
nulle e negative. Per ACSe la temperatura esterna e il suo assestamento non entrano
nel calcolo.
Piccoli prelievi non rilevati e stratificazione possono ancora influire: dati
osservativi, supporto iniziale sotto cinque finestre, nessun comando ACS basato
automaticamente su questa stima. Nessun uso della temperatura esterna per ACS.

Il calcolo condivide con la segmentazione del clima un'unica lettura del database
(prima erano due, e il ciclo dei 15 minuti era passato da 3,5 a 8,1 s). Gli attributi
del sensore restano sotto 15 000 byte, perché il recorder di HA non salva quelli oltre
16 384: se la tabella è più grande si tengono le righe con più osservazioni, e
`righe_omesse` dice quante ne mancano.

## Limiti delle misure climatiche

- I consumi sono misurati elettricamente, ma vanno distinti funzionamento,
  modulazione e standby e verificate le incoerenze dei flag. L'efficacia è una
  pendenza netta della casa: `aggregate` raggruppa codice/tipo/fascia esterna,
  senza sottrarre dispersioni naturali o separare sole, apporti interni,
  temperatura iniziale e setpoint Toshiba. Il setpoint ordinario è diventato
  dinamico dal 19/11: mischiare questi cicli con quelli precedenti a 29 °C può
  cambiare medie e confronti. Il retrostorico importato ha anche temperature
  di zona soltanto orarie; il campionamento live è al minuto. Una frase
  “conviene” non dimostra ancora un confronto causale di efficienza.
- **Qualità al 25/11 12:54:** 60/60 campioni validi nell'ultima ora e 1433/1440
  nelle ultime 24 ore; 7 scarti `dato mancante p_cp`. Ricalcolo alle 12:41:
  206301 campioni, 2650 periodi, 167 statistiche; nessun avviso MQTT. Questo
  verifica raccolta/calcolo, non risolve le lacune o i bias delle stime.
- **Copertura 5–10 °C al 25/11:** 13/29 righe senza W e 19/29 senza periodi
  termici, comprese righe di ventilazione non da forzare al freddo. Toshiba V1
  senza minuti elettrici utili assegnati a questa fascia; V2 solo 28 minuti
  e nessun periodo termico da sola; V3 1855 minuti e 30 periodi da sola.
  Le prove completate in altre condizioni/fasce non colmano automaticamente
  questi vuoti. L'indice caldo 19% è copertura/coerenza media, non accuratezza.
- **Anomalia E84 in 5–10 °C:** la tabella pubblica 45 W da un solo periodo.
  Nel database ci sono tratti validi E84 con CP 36 W e Toshiba 9 W/RPS 0,
  mentre il flag CP compressore risulta ON. È una rappresentazione non valida
  del consumo attivo della coppia HEAT. Isolare e verificare questi periodi
  prima di usarli per l'ottimizzazione, senza cancellare indiscriminatamente
  i minuti di standby che fanno parte del consumo reale. La riga non ha un
  costo termico calcolato, quindi non è quella che sta vincendo il ranking.
- **Temperatura esterna al 25/11 12:54:** valore conservato 6,9 °C, ultima
  lettura affidabile 08:48 (circa 246 minuti), sebbene l'entità sia aggiornata
  più recentemente. Il problema di freschezza descritto sopra resta aperto:
  una fascia esterna assegnata tramite riuso/interpolazione ha incertezza da
  rendere esplicita. Non acquisirla forzando ventilazione fredda sfavorevole.
- La velocità V1 della Nilan (STEP 1) è registrata con codici propri (u=7 e u=8, per esempio E7, E8), fuori dalla numerazione di HA. Non è mai proposta come prova.
