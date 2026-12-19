# Modificare la configurazione di Home Assistant

Ultima verifica: 2026-12-03 (campionamento a richiesta per il ribasso notturno).

## Prerequisiti

- Accesso `ssh home@192.168.1.100`. `home` non ha sudo: i comandi privilegiati passano dall'utente `minipc` (`ssh -t minipc@192.168.1.100 'sudo …'`).
- La configurazione è in `/opt/homeassistant/config`, montata nel container `homeassistant` come `/config`. È un repository git (`lucarebesan/home-assistant-config`, branch `main`).
- I file sono di root: `home` non li può modificare direttamente.
- Token API di HA (long-lived) in `~/.config/ecm/ha_token` sul server, permessi 600. Non stamparlo e non copiarlo altrove: usarlo solo come `$(cat ~/.config/ecm/ha_token)` dentro i comandi remoti.

## Passaggi

1. Copiare il file sul PC, modificarlo e ricopiarlo nel container:
   ```sh
   scp home@192.168.1.100:/opt/homeassistant/config/automations/nilan/07_ecm_ricambio_aria_minimo.yaml .
   # modifica locale
   scp 07_ecm_ricambio_aria_minimo.yaml home@192.168.1.100:/tmp/
   ssh home@192.168.1.100 'docker cp /tmp/07_ecm_ricambio_aria_minimo.yaml homeassistant:/config/automations/nilan/ && docker exec homeassistant chown 0:0 /config/automations/nilan/07_ecm_ricambio_aria_minimo.yaml'
   ```
   Mantenere i permessi 644.
2. Controllare la configurazione:
   ```sh
   ssh home@192.168.1.100 'docker exec homeassistant python -m homeassistant --script check_config -c /config'
   ```
3. Ricaricare senza riavviare (sostituire il servizio secondo il caso: `automation/reload`, `input_select/reload`, `input_number/reload`, `template/reload`, `command_line/reload`):
   ```sh
   ssh home@192.168.1.100 'curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Authorization: Bearer $(cat ~/.config/ecm/ha_token)" http://127.0.0.1:8123/api/services/automation/reload'
   ```
4. Commit e push **dall'interno del container**: lì c'è la deploy key. Il quoting inline si rompe, quindi conviene uno script passato da stdin.
   ```sh
   cat > /tmp/commit.sh <<'EOF'
   cd /config
   G="git -c safe.directory=/config -c user.name=NOME -c user.email=EMAIL"
   $G add automations/nilan/07_ecm_ricambio_aria_minimo.yaml
   $G commit -m "messaggio"
   GIT_SSH_COMMAND="ssh -i /config/.ssh/github_homeassistant -o UserKnownHostsFile=/config/.ssh/known_hosts -o StrictHostKeyChecking=yes" $G push origin main
   EOF
   ssh home@192.168.1.100 'docker exec -i homeassistant sh -s' < /tmp/commit.sh
   ```
   - Nel container l'identità git non è configurata: passarla con `-c` (per esempio quella dell'ultimo commit, `git log -1 --format='%an %ae'`).
   - Senza `GIT_SSH_COMMAND` il push fallisce con "Host key verification failed".
   - **Aggiungere solo i file modificati.** In `custom_components/` ci sono aggiornamenti HACS mai committati (alexa_media, solax_modbus, sonoff): non vanno inclusi.

## Verifica

- Leggere lo stato delle entità interessate via API: `GET /api/states/<entity_id>`.
- `docker logs --since 10m homeassistant` senza nuovi errori.

## Sonoff rinominato in eWeLink ma vecchio nome o `unavailable` in HA

Verificato il 20/11 con il Sonoff MINI ora chiamato `Albero`: l'ID eWeLink è
rimasto lo stesso di `NATALE`, ma HA mostrava ancora il vecchio nome e lo stato
`unavailable`. Prima di eliminare l'entità, confrontare l'ID nelle due app e
ricaricare la sola integrazione Sonoff, con l'ok dell'utente. La versione
installata rilegge l'elenco dispositivi dal cloud durante il reload e conserva
l'`entity_id` quando l'ID del dispositivo non cambia.

1. Verificare l'unica voce con `domain: sonoff` in
   `/opt/homeassistant/config/.storage/core.config_entries` e annotarne
   l'`entry_id` (al 20/11: `01JTFNBNSJR51RR819CQTWM7EZ`). Non stampare i dati
   di autenticazione presenti nello stesso file.
2. Eseguire `docker exec homeassistant python3 -m homeassistant --script check_config -c /config`.
3. Chiamare `POST /api/services/homeassistant/reload_config_entry` con JSON
   `{"entry_id":"<entry_id>"}` e bearer token letto sul mini PC da
   `~/.config/ecm/ha_token`, senza stamparlo. Non riavviare HA e non inviare
   comandi ai dispositivi.
4. Verificare via API `GET /api/states/<entity_id>`: nome, disponibilità e
   stato; controllare anche il registro dispositivi e i nuovi errori Sonoff
   nel log. Se il cloud non risponde, valutare prima l'autenticazione e la
   connessione: il reload può ripiegare sulla cache e non aggiornare il nome.

Il 20/11 il POST ha restituito HTTP 200; dopo 5 secondi
`switch.sonoff_1000b62fe2` era disponibile, con nome `Albero` e stato `on`.
Non è stata comandata la luce. Gli altri due Sonoff natalizi sono rimasti
`unavailable`.

## Automazione dei tre Sonoff natalizi (stagione 2026–27)

Il file sorgente è `automations/luci/natale_sonoff_2026_2027.yaml` nel repo HA;
in HA l'entità è `automation.natale_tre_sonoff`. Commit di installazione
`048bd15` sul branch `main`. Controlla gli ID, non i nomi, dei tre Sonoff:
`1000b62fe2` (`Albero`, ex `NATALE`), `1000b5ed90` (`NATALE ESTERNO` dal
21/11, ex `ESTERNO NATALE`) e
`1000e48846` (`NATALE INGRESSO` dal 21/11, ex `INGRESSO NATALE`).

- Dal 20/11/2026 al 06/01/2027 compreso: accende tutti e tre al tramonto e
  spegne alle 23:00. Dal 22/11 (commit HA `5a260f5`) alle 06:00 accende
  **solo Albero**, fino all'ora corrente di `input_datetime.nilan_mattina`
  (08:30 alla verifica del 20/11); Ingresso ed Esterno restano spenti al mattino.
- Il 25/12/2026 non esegue lo spegnimento di `nilan_mattina`: **solo Albero**
  resta programmato acceso dalle 06:00 alle 23:00. Ingresso ed Esterno seguono
  comunque il solo orario serale, anche dopo riavvio o ritorno disponibili.
- Dal 07/01/2027 l'automazione resta caricata, ma i trigger non inviano più
  comandi. Non riparte automaticamente la stagione successiva.
- Le entità `unavailable`/`unknown` sono saltate. Quando una delle tre passa
  da `unavailable` a disponibile, o dopo l'avvio di HA, la regola applica lo
  stato previsto per l'ora corrente. Se una riassociazione eWeLink cambia
  l'ID Sonoff, aggiornare l'`entity_id` in trigger e azioni dopo averlo
  verificato nel registro HA.

Per modificare: `git fetch` e `git status` nel repo HA prima di scrivere;
toccare solo questo file e conservare le automazioni spente a mano. Eseguire
`check_config`, poi `POST /api/services/automation/reload`, verificando che
`automation.natale_tre_sonoff` sia `on` e che nessuna automazione prima `off`
sia stata accesa. Controllare il trace al prossimo trigger previsto e gli
stati dei Sonoff, senza azionarli manualmente durante la verifica. Committare
e fare push del solo file modificato. Per ripristinare la situazione precedente,
disattivare `automation.natale_tre_sonoff` in HA e rimuovere questo solo file
dal repo HA con commit e push; fare `check_config` e reload automazioni.

## Protezione luce centrale termica

Dal 22/11, commit HA `5a260f5`, il package
`packages/centrale_termica_sicurezza.yaml` aggiunge due automazioni abilitate:

- `automation.centrale_termica_spegnimento_dopo_30_minuti`: segue
  `switch.5_notte_relay48066_r5`, con scadenza puntuale a 30 minuti e controllo
  di recupero ogni minuto. Ora di accensione e ciclo attivo sono persistenti
  (`input_datetime.centrale_termica_accesa_da`,
  `input_boolean.centrale_termica_ciclo_attivo`), così un riavvio o una
  disconnessione non azzera un ciclo noto. Dopo uno spegnimento il ciclo termina;
  una nuova accensione OFF→ON avvia un nuovo conteggio. Dopo il comando attende
  fino a 10 secondi la conferma OFF e notifica sul telefono; in caso di mancata
  conferma avvisa e riprova al minuto successivo.
- `automation.centrale_termica_avviso_accensione_senza_pulsante`: a ogni
  transizione OFF→ON attende 3 secondi e confronta l'ora con l'ultima pressione
  OFF→ON osservata su `binary_sensor.5_notte_relay48066_i5`, conservata in
  `input_datetime.centrale_termica_ultimo_pulsante`. Se manca una pressione
  nella finestra da −3 a +3 secondi, invia un avviso a
  `notify.mobile_app_iphone_luca`. La notifica dice **senza pulsante rilevato**:
  un impulso breve può sfuggire al polling. Non attribuisce il comando a una
  persona e non genera falsi avvisi di accensione solo per riconnessione/avvio.

**Verifica:** entrambe ON, luce e I5 leggibili, helper presenti. I test del
22/11 hanno verificato soglia 1799/1800/1801 secondi, conservazione del ciclo,
nuovo ciclo e correlazione del pulsante con impulsi prima/dopo l'accensione.
Le automazioni sono state caricate senza riavvio e senza azionare la luce per
provarle. Al nuovo episodio del 25/11 è verificata la chiamata al servizio di
notifica iPhone e l'avvio del ciclo persistente (dettagli nel diario del mese).
Spegnimento reale dopo 30 minuti e ricezione delle notifiche sul telefono
restano da osservare sul campo.

**Ripristino:** spegnere soltanto queste due automazioni per sospendere le
protezioni. Per rimuoverle eliminare il solo nuovo package dal repo HA con
commit/push, `check_config` e reload automation/input_boolean/input_datetime.
Per Natale il backup precedente del 22/11 è in
`/config/tmp/backup_natale_mattino_20261122/` nel container HA.

## Manutenzione dei tre filtri ECM

Dal 27/11/2026 il package `packages/filtri_ecm.yaml` nel repo HA (commit
`a6a4f10`) mantiene data e numero di pulizie per tre filtri. Il 27/11 Luca ha
confermato i dati iniziali: ultima manutenzione **29/07/2026** per tutti,
Compact P pre-temperamento **4/4** (ricambio `FILTRO-N-004`, 430×425×48 mm),
lato esterno **2/2** (`FILTRO-N-002`, stessa misura), ritorno Compact P
**2/4** (codice ancora da inserire). La prossima scadenza è il 27/10/2026:
sono già scaduti. Solo i due pre-temperamento richiedono ora la sostituzione;
il ritorno può essere pulito. Il periodo è di **90 giorni** dall'ultima azione.

- Gli `input_datetime.filtro_*_ultima_manutenzione` e
  `input_number.filtro_*_pulizie` sono persistenti: **non usare `initial`** nel
  package, perché ripristinerebbe il valore iniziale a ogni riavvio.
- `automation.ecm_filtri_promemoria_manutenzione` invia alle **09:00** un avviso
  distinto per filtro a −15, −10, −5 giorni e poi ogni giorno dal giorno
  seguente a −5 finché la manutenzione non è registrata. Ogni filtro ha un
  `tag` proprio: gli avvisi successivi sostituiscono il precedente sul telefono.
  Se il limite pulizie è raggiunto mostra **Sostituito** e **Non ancora**;
  altrimenti anche **Pulito**.
- `automation.ecm_filtri_registra_risposta_iphone` gestisce l'evento
  `mobile_app_notification_action`. **Non ancora** non cambia nulla.
  **Pulito** incrementa di uno il conteggio; **Sostituito** lo azzera.
  Entrambi impostano la data di manutenzione al giorno corrente e fanno
  ripartire i 90 giorni. L'identificatore del pulsante contiene la data del
  ciclo: risposte a notifiche vecchie o doppie vengono ignorate. Non registrare
  la manutenzione prima del lavoro reale.
- Lo stato è anche nella tab `/ecm-v2/filtri`, sorgente
  `sorgenti/ha-ecm-v2/ecm_v2.yaml` del repo `home-server`.

**Verifica del 27/11:** `check_config` riuscito; reload dei soli domini
`input_datetime`, `input_number`, `automation`; sei helper valorizzati ai
dati confermati, due automazioni ON. Un evento simulato con data di ciclo
superata non ha modificato le date. L'automazione di promemoria è stata
richiamata una volta e HA ha accettato l'invio dei tre avvisi; la ricezione
di tutti e tre sull'iPhone è stata confermata da Luca. I pulsanti compaiono
espandendo la notifica con una pressione prolungata, come previsto da iOS.
Un'azione reale di manutenzione richiede ancora verifica sul campo.
Nessun impianto è stato comandato.

**Ripristino:** spegnere solo `automation.ecm_filtri_promemoria_manutenzione`
per sospendere gli avvisi senza perdere i dati. Per rimuovere la funzione,
esportare prima i sei helper se si vogliono conservare data e conteggi;
rimuovere soltanto `packages/filtri_ecm.yaml` con commit/push nel repo HA,
eseguire `check_config` e ricaricare `automation`, `input_datetime`,
`input_number`. Rimuovere la tab Filtri dalla plancia seguendo la procedura
`dashboard-ecm-v2.md`, ripartendo dal backup precedente.

## Attenzioni

- **Pausa Higeco disponibile:** il file
  `/config/tmp/nilan_gateway_paused` interrompe prima di ogni chiamata a
  `.171` `nilan_batch.py`, `nilan_sensor.sh`, `nilan_write.sh` e
  `nilan_gest_split_automode.sh`. Guardie nei commit HA `9426e1a` e
  `a25c787`, backup precedente in
  `/config/tmp/backup_nilan_gateway_pause_20261127`. Attivata
  temporaneamente il 27/11 su richiesta di Luca, poi rimossa su sua richiesta:
  alla verifica delle 13:16 il file era assente e HA leggeva 40 valori.
  Dal commit HA `09aa04a` i guasti completi attivano attesa condivisa di
  5 minuti, poi prove leggere ogni 30 minuti. Dettagli e rollback in
  `gateway-higeco.md`.

- **Mai `docker stop` su HA prima di spegnere il server**: dopo il riavvio il container resta fermo. Per spegnere usare `poweroff`; per riavviare HA usare `docker restart homeassistant`.
- Il database del recorder (`/config/home-assistant_v2.db`, circa 3 GB su HDD lento) va interrogato solo in sola lettura (`file:...?mode=ro`), un'entità alla volta, senza `COUNT(*)` né scansioni complete: fanno salire l'I/O di tutto il server.
- Lo storico del recorder dura 7 giorni; le statistiche orarie (`statistics`) restano più a lungo.
- Le dashboard storage si possono aggiornare senza riavvio via WebSocket `lovelace/config/save`: vedi `dashboard-ecm-v2.md`.

## Spegnimento luci con la sicurezza assenza delle chiusure

Dal commit HA `ce934d3`, l'automazione
`automation.chiusure_meteo_assenza_casa` richiama
`script.chiusure_spegni_luci_assenza` subito dopo avere forzato o riaffermato
`input_select.meteo` su `PIOGGIA` per assenza di Luca e Alice senza ospiti. I
richiami da conservare sono tre: prima attivazione, sicurezza assenza già attiva
e scadenza della deroga ospiti con casa ancora vuota.

La lista esplicita delle 60 uscite approvate è nel package
`packages/chiusure_ospiti.yaml`; la classificazione e le esclusioni fanno fede
nel diario di novembre 2026. Lo script comanda solo le uscite che risultano ON e
scrive nel logbook l'esito dopo due secondi. Non eseguirlo manualmente durante
un controllo ordinario: spegnerebbe realmente le luci incluse. Verificare invece
che l'entità esista, sia OFF e che `last_triggered` cambi soltanto in
corrispondenza di una reale forzatura assenza.

Questa logica non mantiene le luci bloccate su OFF: le spegne puntualmente nei
tre percorsi sopra indicati. Un eventuale blocco continuo durante le ferie
lontane richiede una decisione separata sulle eccezioni manuali ed emergenza.
Il backup precedente al deploy è in
`/tmp/backup_chiusure_luci_assenza_20261116_2205/`.

## Aperture per riscaldamento solare, anche in inverno

Dal 17/11, commit HA `c0b608d` e `5c6e833`, le tre automazioni in
`automations/chiusure/chiusure_meteo_sole_azimut.yaml`,
`chiusure_meteo_pioggia.yaml` e `chiusure_riscaldamento_sole_richiesta.yaml`
gestiscono il guadagno solare in entrambe le stagioni.

- **INVERNO:** SOLE+AZIMUT può aprire le sole chiusure raggiunte dal sole con
  richiesta termica della zona attiva. La richiesta si attiva sotto il limite
  superiore ECM e termina da limite +0,5 °C, come prima. Il ramo invernale si
  ferma prima delle azioni estive di ombreggiamento.
- **ESTATE:** la richiesta si attiva sotto il limite inferiore ECM e mantiene
  l'isteresi di 0,5 °C; è comunque bloccata al limite superiore, durante una
  richiesta/attività di COOL o DRY Toshiba, CP in raffrescamento, Free Cooling
  ATTIVATO/PREPARAZIONE o selezione manuale COOL/DRY. Richiede temperatura
  esterna affidabile numerica, età 0–60 minuti e non oltre 0,5 °C sopra la
  temperatura della singola zona. Con dati esterni mancanti o vecchi non apre
  per scaldare. Le normali azioni estive di ombreggiamento restano operative.
- **Assenza:** PIOGGIA forzata con pre-assenza SOLE permette le stesse aperture
  selettive anche in INVERNO; PIOGGIA esenta dalla richiusura soltanto le
  facciate al sole con consenso termico attivo. Cambio di richiesta e azimut
  usano il ramo di controllo già periodico a 2 minuti; alla perdita del
  consenso o del sole l'eccezione cessa. PIOGGIA senza pre-assenza SOLE non
  riceve eccezioni.

Azimut e orari precedenti conservati: lavanderia 60–110°, studio/divano
90–180°, cucina/matrimoniale/sottotetto 160–280°, Leo/scala 240–300°.
Finestra ordinaria da `nilan_mattina +15 minuti` a 100 minuti prima del
crepuscolo; lavanderia anticipata dopo l'alba nella propria fascia di azimut.
Serve sole sopra l'orizzonte. ALE e bagno non entrano nel riscaldamento solare.
Le azioni sono sulle tapparelle/frangisole, non sull'apertura dei serramenti.

**Verifica:** i quattro booleani `riscaldamento_sole_*` devono seguire le
temperature e, d'estate, i consensi sopra descritti. Non forzare le condizioni
per collaudare le chiusure: attendere i normali azimut e controllare posizioni
e `last_triggered`. Il 17/11 sono passati 19 controlli sintetici su estate,
inverno, dati mancanti, raffrescamento, pioggia e instradamento dei trigger;
`check_config` riuscito e reload automation senza cambi ON/OFF preesistenti.
La sequenza completa sul campo attraverso tutti gli azimut non è ancora
stata osservata.

**Ripristino:** originali in `/config/tmp/backup_sole_inverno_20261117/` nel
container HA. Ripristinare i soli tre file, eseguire `check_config` e
`automation.reload`; conservare gli stati ON/OFF e rivalutare la richiesta
solare solo se la relativa automazione è abilitata.

## Ricambio minimo invernale con riserva batteria dal 25/11

La `07` (`automations/nilan/07_ecm_ricambio_aria_minimo.yaml`, commit HA
`37b5ef5`) punta di norma a 2 volumi in ciascuna finestra `01–09`, `09–17`,
`17–01`. Il sensore dei volumi conta la ventilazione reale già svolta dalla
Compact P, compresi i cicli per l'umidità. La `07` valuta il costo del volume
residuo usando i W appresi per la velocità che sceglierebbe entro la scadenza,
oppure W di ripiego senza dati appresi affidabili. Somma il carico base previsto
fino a `nilan_mattina` dal profilo orario di casa, oppure dal carico base corrente
se il profilo è incompleto. La stima usa 20 kWh nominali e non prevede i carichi
climatici futuri né la produzione FV futura.

Se la stima con 2 volumi porta il SOC sotto il 15%, l'obiettivo passa a 1. Se il
FV corrente copre il carico e la Compact P per la velocità prevista con 150 W di
margine, e il piano sta entro tramonto, fine fascia giorno e fine finestra, la
`07` può partire subito per mantenere 2 volumi. Con dati batteria o carico base
indisponibili vale l'obiettivo standard. Il ramo estivo e le soglie della `06`
restano indipendenti da questa stima. La `07` aggiorna la decisione al controllo
periodico e nei trigger già previsti.

**Verifica:** leggere la traccia della `07`, in particolare `obiettivo_inverno`,
`riserva_insufficiente_inv`, `fv_sufficiente_inv` e `ricambio_dovuto_inv`. Alle
12:58 del 25/11 la traccia reale ha scelto 1 volume con SOC 16% e FV insufficiente,
rimandando l'avvio perché mancavano circa quattro ore alla fine della finestra.
Il completamento reale del volume e il ramo con surplus FV sono da osservare.

**Limite osservato il 27/11 alle 08:30–08:33:** la scelta viene ricalcolata
ogni minuto anche durante un ricambio avviato, senza mantenerne agganciata la
richiesta fino al completamento. Al passaggio notte/giorno entra fra i
candidati V4, più conveniente secondo i W appresi per volume; il minor tempo
necessario sposta in avanti l'avvio e può interrompere temporaneamente V3.
Con 0,841 volumi, obiettivo 1, SOC 11% e FV 0 W, la traccia delle 08:33
sceglie V4 per 0,159 ore (9,54 minuti, 96,513 Wh stimati), ma con
`ore_fino_avvio_inv=0.058` dichiara `ricambio_dovuto_inv=false` e richiesta 0.
È una pausa di pianificazione, non completamento del volume né blocco
diretto per SOC basso; avvio previsto dopo circa 3,5 minuti secondo quella
traccia. Verificare il completamento reale separatamente. Possibile miglioria:
evitare l'interruzione al cambio velocità/obiettivo di un ciclo già avviato;
nessuna correzione applicata durante la diagnosi. Episodio nel diario.

**Ripristino:** il file precedente è in
`/config/tmp/backup_ricambio_inverno_20261125.HegkCH/`. Ripristinare il solo
YAML della `07`, poi eseguire `check_config`, reload automazioni e verifica.

## Umidità lavanderia a blocchi lunghi dal 14/11

La `06-ECM HUMIDITY OVERRIDE` del commit HA `a25c615` sostituisce i richiami di
15 minuti a inizio ora, che facevano scendere l'umidità solo temporaneamente.
Con sensore lavanderia valido (batteria almeno 10%), il superamento stabile del
75% avvia da solo un primo blocco continuo: V4 nella fascia giorno
`nilan_mattina`–`nilan_serale`, V3 fuori fascia, mai V1. Il blocco termina sotto
il 70% oppure dopo 90 minuti. Dopo la fine attende almeno 120 minuti; se serve
ancora, avvia un blocco di 60 minuti. I richiami successivi sono separati da
almeno 180 minuti. Un cambio di fascia durante il blocco adegua V4/V3 al minuto
successivo.

La `06` pubblica solo `emc_richiesta_ventilazione_umidita` e la velocità
richiesta. La `07` conserva la priorità operativa e arbitra con il massimo tra
ricambio e umidità. Se la `07` ventila mentre la `06` è in pausa, la `06` non
parte né modifica la velocità: aggiorna la fine del lavoro utile e ricomincia la
propria pausa dalla cessazione del ricambio. In questo modo il ricambio conta
anche come trattamento dell'umidità e non viene duplicato.

Helper aggiunti in `packages/ecm_helper.yaml`:
`input_boolean.ecm_umidita_richiamo_lungo_eseguito` distingue la pausa iniziale
da quella ricorrente; `input_datetime.ecm_umidita_ultimo_blocco_fine` conserva
la fine dell'ultimo blocco o dell'ultima ventilazione `07` conteggiata. Il
rientro sotto il 70% azzera ciclo e richiami, così un nuovo superamento del 75%
riceve un nuovo blocco iniziale. Non esiste un azzeramento a orario fisso.
CP HEAT/OFF e l'eventuale campionamento della temperatura esterna restano
responsabilità della `07`.

**Verifica:** con umidità sotto soglia devono risultare `06`, `07` e WRITE ON,
richiesta umidità OFF, velocità umidità 0 e primo ciclo non esaurito. Dopo una
doccia controllare nel logbook la partenza autonoma della `06`, V4 di giorno o
V3 di notte, CP HEAT/OFF scelto dalla `07`, durata reale e andamento
dell'umidità. Non avviare manualmente la ventilazione durante la prova.

**Ripristino:** i file precedenti sono in
`/config/tmp/backup_umidita_blocchi_20261114_1720/`. Copiare nel container
`06_ecm_humidity_override.yaml` e `ecm_helper.yaml`, eseguire `check_config`,
ricaricare nell'ordine `input_boolean`, `input_datetime`, `automation` e
verificare le richieste prima di lasciare la `06` attiva.

## Isolamento ACS temporaneo dal 09/11

Il commit HA `8e156b3` lascia attiva `00-NILAN WRITE` con un blocco iniziale che
scrive ACS e, durante una prova temporizzata, CP HEAT; il vecchio ramo
ECM è irraggiungibile. Dal 09/11 il ramo isolato accetta anche il ricambio
invernale della `07`, e dal 10/11 il riscaldamento ambiente della `10`.
`05 ECM ACS MANAGER` gestisce anche la copertura
serale con resistenza; `packages/ecm_acs_prova_caldo.yaml` contiene guardia
e helper. Le altre automazioni decisionali ECM, salvo `06`, `07` e `10`,
restano spente: l'elenco e i
risultati della prima prova sono nel diario del 09/11.

Dal commit HA `423b2da` il blocco ACS della WRITE opera in entrambe le
stagioni. In INVERNO inoltra il setpoint tecnico 20 °C per escludere l'ACS
dedicata, il setpoint della resistenza e CP HEAT solo nei cicli sorvegliati.
In ESTATE inoltra il setpoint ACS dedicata limitato a 25–50 °C e usa
ventilazione V1 solo quando il bollitore basso è sotto quel setpoint e le
zone non sono in protezione freddo. Con protezione freddo usa 25 °C,
ventilazione OFF e consente la resistenza solo dopo aver verificato la CP
dedicata al minimo e il ventilatore fermo. I comandi climatici ECM generali
restano esclusi. La WRITE non inoltra riscaldamenti se il bollitore alto o
basso è a 60 °C; se la resistenza è ancora alta e la parte alta raggiunge
60 °C, invia il setpoint di base 38 °C. Il limite macchina letto da HA era
80 °C il 09/11: la soglia software non garantisce assenza di inerzia termica.

Per il **minimo invernale del bollitore basso**, la nuova automazione avvia
CP HEAT V2 sotto 25 °C solo con compressore e ventilatore fermi, ACS dedicata
a 20 °C, resistenza a 38 °C, zone sotto 23,5 °C e sensori validi. Ogni ciclo
dura almeno 15 e al massimo 20 minuti (dal commit HA `249e12e`, per evitare
cicli brevi del compressore): la guardia lo ferma a 25 °C solo dopo 15 minuti,
mentre gli stop di sicurezza restano immediati (aria immessa fredda rispetto alle medie delle zone o per dati invalidi.
Una nuova prova attende almeno 30 minuti dopo la scadenza del ciclo
precedente. Verificare `input_boolean.ecm_acs_minimo_t12_attivo`, inizio/fine
del ciclo, ventilazione V2, bollitore basso e motivo di arresto nel logbook.
Questa soglia è un tentativo di recupero, non una garanzia fisica di 25 °C
in ogni condizione.

Per controllare la preparazione serale, leggere in HA
`input_number.ecm_acs_ora_uso_appresa` (ore decimali),
`input_number.ecm_acs_campioni_appresi`, bollitore alto/basso e
`input_number.ecm_acs_resa_t11_resistenza`. La scadenza della `05` è
30 minuti prima dell'ora appresa se ci sono almeno tre eventi validi;
in caso contrario vale 17:10. L'avvio effettivo è anticipato in base ai
gradi mancanti e alla resa conservativa della resistenza. Verificare il
comando `input_number.acs_r_set` e il setpoint reale della CP, poi la
temperatura del bollitore alto alla scadenza. Il ramo FV/batteria può
riscaldare prima dell'avvio di copertura.

Dal commit HA `ad17e6f` la copertura invernale usa il bollitore basso per
scegliere l'obiettivo del bollitore alto: **50 °C** con basso <30 °C,
**47 °C** con basso da 30 a <35 °C, **44 °C** con basso ≥35 °C (anche
oltre 40 °C, per scelta esplicita di Luca). Il setpoint della resistenza
coincide con l'obiettivo: 50/47/44 °C (corretto nel commit HA `a60d704`); al raggiungimento
dell'obiettivo torna al valore di base 38 °C. La scadenza resta 30 minuti
prima dell'ora di utilizzo appresa.

Dal commit HA `249e12e` (richiesta di Luca) la preparazione serale si fa **una volta
al giorno**: raggiunto l'obiettivo, la `05` scrive l'ora in
`input_datetime.ecm_acs_backup_sera_completato` e la resistenza resta a 38 °C fino
al giorno dopo. Unica eccezione: bollitore alto sotto 38 °C, recupero con resistenza
fino a 42 °C a qualsiasi ora, anche dalla rete (`input_boolean.ecm_acs_recupero_38_attivo`),
poi di nuovo 38 °C. L'accumulo con FV/batteria nella finestra 10:00–17:30 resta
possibile anche dopo. Il controllo "completata oggi" usa `>` mezzanotte: un helper
appena creato vale oggi alle 00:00 e non deve contare.

**Setpoint aria della Compact P (dal commit HA `249e12e`).** La Nilan salva ogni
scrittura, quindi la WRITE scrive il setpoint aria solo quando serve. A riposo è
fisso a **17 °C** (in riscaldamento il compressore non parte) e viene scritto una
volta sola. Durante una prova CP HEAT si scrive all'inizio (sensore ambiente CP +
metà isteresi + 0,1 °C) e poi solo se il compressore spento non potrebbe partire o
quello acceso sta per fermarsi (termostato: acceso sotto setpoint − isteresi/2,
spento sopra setpoint + isteresi/2). Anche la guardia, quando ferma, scrive 17 °C.

Prima di un'altra prova, verificare stagione INVERNO, setpoint reale ACS
compressore 20 °C, resistenza non attiva, ventilazione CP spenta, sensori
bollitore/aria/zone validi, `09 ECM MANUALE` e prove automatiche del motore
spenti. Impostare gli helper `input_datetime.ecm_acs_prova_caldo_inizio`
e `_fine`, poi accendere `input_boolean.ecm_acs_prova_caldo_attiva`. La WRITE
usa velocità `input_number.ecm_acs_prova_caldo_velocita` (V2 predefinita) e
la formula di setpoint/isteresi di `09`; la guardia ferma dopo la scadenza
o se l'aria immessa resta sotto le medie delle zone. Verificare dopo lo stop
compressore OFF, ventilazione OFF e setpoint aria di arresto.

Per sospendere subito tutte le scritture automatiche, spegnere prima
`automation.nilan_write` via API HA e verificare le macchine. Prima di
ripristinare la vecchia WRITE generale, lasciare l'automazione spenta,
ripristinare i file dal commit precedente `7ba3f03` in una copia di lavoro,
eseguire `check_config` e `automation.reload`, poi decidere esplicitamente
quali decisori ECM riaccendere. Non riaccendere la vecchia WRITE con tutte
le automazioni ECM ancora in stato sconosciuto.

## Riscaldamento ambiente invernale dal 10/11

Il primo commit HA `4b1dff7` è stato sostituito lo stesso giorno perché applicava
al riscaldamento soglie generiche non concordate (20/21,2 °C), un'eccedenza FV
fissa di 1000 W e CP HEAT come fonte ambiente. La versione vigente è il commit
HA `d29a722`, poi aggiornata nella matrice dal commit HA `335b878` e nella
modulazione Toshiba dai commit `cf449de`, `06edcf8` e `0f4b9ef`; i file sono
`10_ecm_inverno.yaml` e `packages/ecm_helper.yaml`. Il ramo WRITE accetta ora
il setpoint Toshiba dinamico a passi di 0,5 °C.

La `10` è accesa, gira ogni minuto solo in INVERNO e con `ecm_manuale` in AUTO e
usa le medie zona a 10 minuti. Tutte le soglie derivano dinamicamente da
`input_number.t_min_inverno`, impostato a 20,5 °C alla verifica. La matrice base è:

| Fascia | Zona | Avvio sotto | Recupero fino a | Con T min 20,5 °C |
|---|---|---:|---:|---:|
| GIORNO | giorno | T min | T min + 0,5 | 20,5 → 21,0 °C |
| GIORNO | notte | T min − 0,5 | T min | 20,0 → 20,5 °C |
| NOTTE | giorno | T min − 1,0 | T min − 0,5 | 19,5 → 20,0 °C |
| NOTTE | notte | T min − 1,5 | T min − 1,0 | 19,0 → 19,5 °C |

Ogni zona ha una memoria di recupero distinta; basta una zona sotto il proprio
limite per chiedere calore e il suo recupero resta attivo fino alla soglia della
quarta colonna.

### Riduzione dei minimi durante l'assenza

Dal commit HA `48d1e29`, se `zone.chiusure_casa` (raggio 250 m) non contiene
né Luca né Alice per almeno due minuti e `input_select.ospiti_a_casa` vale
`Nessun ospite`, l'automazione `ECM - Gestione assenza temperatura` attiva
`input_boolean.ecm_assenza_attiva` e conserva l'inizio in
`input_datetime.ecm_assenza_inizio`. L'offset pubblicato da
`sensor.ecm_offset_temperatura_assenza` è:

| Assenza continuativa | Riduzione dei limiti inferiori |
|---|---:|
| da 0 a meno di 3 ore | 0 °C |
| da 3 a meno di 12 ore | −0,5 °C |
| da 12 a meno di 24 ore | −1,0 °C |
| da 24 a meno di 36 ore | −1,5 °C |
| da 36 ore in poi | −2,0 °C |

Scaglioni aggiornati il 19/11 nel commit HA `8181ab9`. Il calcolo usa
il tempo trascorso dall'inizio dell'assenza confermata. Lo stato
pubblica il valore positivo da sottrarre. L'attributo `livello` usa lo stesso
tempo non arrotondato del calcolo.
Per ripristinare la curva operativa precedente usare
`/config/tmp/backup_ecm_curva_assenza_20261119/ecm_helper_precedente_attivo.yaml`,
quindi eseguire `check_config` e ricaricare template e automazioni.

La `10` sottrae questo valore a `T min` solo per calcolare avvio e recupero di
entrambe le zone nelle fasce GIORNO e NOTTE; non modifica l'helper impostato
dall'utente. Il massimo di accumulo resta quello di
`input_number.ecm_inverno_massimo_accumulo` (23,5 °C alla verifica), quindi
FV o batteria favorevoli possono accumulare calore anche a casa vuota.

Quando almeno una persona rientra nella zona da 250 m o viene attivata la
deroga ospiti, l'offset torna subito a zero. Stati zona/ospiti `unknown` o
`unavailable` non dichiarano la casa vuota. Booleano e ora di inizio sono
persistenti per conservare lo scaglione dopo un riavvio; questo recupero non è
stato provato con un riavvio reale durante un'assenza. Per verificare leggere
anche `sensor.ecm_ore_assenza`; a casa occupata deve valere 0 insieme all'offset.
Il backup precedente al deploy è in `/tmp/backup_ecm_assenza_20261116/` sul
mini PC.

#### Rientro da oltre 50 km

Dal commit HA `f85f019` esistono anche le zone storage `zone.25km` e
`zone.50km`, concentriche a `zone.home`; il registro precedente è salvato in
`/tmp/backup_ecm_rientro_lontano_20261116/zone`. Quando entrambi risultano
oltre 50 km, l'assenza è attiva e non ci sono ospiti, dopo due minuti si arma
`input_boolean.ecm_ferie_lontane_attive`.

Il primo ingresso di almeno una persona nella zona da 50 km apre una finestra
di rientro di sei ore (`input_boolean.ecm_rientro_lontano_attivo` e
`input_datetime.ecm_rientro_lontano_inizio`). Se l'assenza ha già superato
36 ore, l'offset viene anticipato così:

| Posizione durante il rientro | Offset applicato |
|---|---:|
| entro 50 km, ma fuori da 25 km | −1,0 °C |
| entro 25 km, ma fuori da 10 km | −0,5 °C |
| entro 10 km | 0 °C |

La rampa vale soltanto entro sei ore dall'ingresso nella zona da 50 km; dopo
torna l'offset ordinario di assenza. Il rientro nella zona da 250 m o la deroga
ospiti azzerano assenza, ferie e rientro. Alla verifica subito dopo la creazione,
i centri 25/50 km coincidevano geometricamente con `zone.home` e le posizioni
di Luca e Alice erano all'interno, ma i contatori delle due nuove zone erano
ancora 0 in attesa di una rivalutazione dei tracker: verificare il primo
aggiornamento GPS e il primo viaggio reale prima di considerare validata la
sequenza completa.

#### Campionamento esterno dopo tre ore

Dal commit HA `6b7e400`, in inverno la 07 può avviare CP HEAT V2
quando sono passate almeno tre ore dal timestamp dell’ultima lettura
esterna valida, anche senza richiesta di ricambio. Il ramo autonomo
richiede WRITE attiva, CP a riposo e letture di zona e sonda numeriche.
Restano prioritarie ACS e Free Cooling. Fra i tentativi autonomi devono
passare almeno 30 minuti dall’avvio precedente.

La 07 riconosce stabilità con ventola V2 effettiva da almeno un minuto,
campione recente e variazione non superiore a 0,2 °C rispetto alla lettura
del controllo precedente, dopo almeno due minuti dall’avvio. Alla stabilità
salva la misura e ricalcola subito il ricambio ordinario. A 20 minuti chiude
il tentativo senza pubblicare come stabile una misura non confermata.

Per ripristinare, copiare il file da
`/config/tmp/backup_ecm_esterna_3h_20261209_g5v4rfrz/07_ecm_ricambio_aria_minimo.yaml`
al percorso originale, validare e ricaricare le automazioni.

#### Anticipo serale del riscaldamento

In INVERNO/AUTO e fascia GIORNO la `10` mira a portare la media a
10 minuti della zona giorno a `input_number.t_min_inverno + 0,5 °C`
alle 18:00. Usa il valore base del minimo, prima della correzione per
assenza (commit HA `a4b0912`, verificato il 01/12).
Per iniziare la media deve essere sotto l'obiettivo e almeno uno tra Luca e
Alice deve risultare tra i membri di `zone.50km`. Un conteggio generico
positivo senza uno dei due nomi, posizione mancante per entrambi o zona non
disponibile non danno il consenso. Questo controllo vale anche per assenze
inferiori a 36 ore e si aggiorna a ogni cambio della zona e almeno ogni minuto.

L'anticipo stimato divide i gradi mancanti per la resa Split appresa,
se confermata e con affidabilità almeno 0,4. La stima iniziale usa
un intervallo prudente di 0,12–0,24 °C/ora e 0,24 °C/ora come ripiego,
aggiunge 15 minuti e limita l'anticipo a cinque ore. Il raggiungimento
dell'obiettivo resta da verificare nelle prime serate utili.

`input_boolean.ecm_inverno_anticipo_serale_attivo` mantiene il recupero fino
a 0,5 °C sopra l’obiettivo serale anche dopo le 18:00, finché è fascia
GIORNO e resta il consenso
geografico. Nessuna richiesta nuova di anticipo dopo le 18:00. L'anticipo
può richiedere calore anche senza surplus, segue trend e modulazione
della zona giorno e rispetta il massimo, la permanenza e la gestione
ordinaria di recupero e accumulo. Il latch parte da OFF dopo un riavvio HA.
Le transizioni sono nel logbook della `10`.

Per ripristinare le soglie fisse usare il backup del 01/12 in
`/config/tmp/backup_ecm_soglia_serale_20261201_c8alpuga/10_ecm_inverno.yaml`,
poi eseguire `check_config` e ricaricare `automation`.

Per ripristinare il solo orario delle 18:30 usare
`/config/tmp/backup_ecm_anticipo_1800_20261125.nnGJKm/10_ecm_inverno.yaml`,
poi eseguire `check_config` e ricaricare `automation`.
Per ripristinare i due file precedenti usare
`/config/tmp/backup_ecm_anticipo_serale_20261119/`, poi eseguire
`check_config` e ricaricare `input_boolean` e `automation`.

Sopra il minimo non esiste più il vecchio target 21,2 °C. Se l'energia è
favorevole, l'accumulo può proseguire fino al massimo comune modificabile
`input_number.ecm_inverno_massimo_accumulo`, inizialmente 23,5 °C; raggiungerlo in
una delle due zone arresta subito la richiesta. Di giorno l'avvio usa i consensi
stabili FV/batteria già condivisi con ACS; durante il ciclo verifica importazione
rete, scarica batteria, FV e consumo base. Di notte stima il SOC al mattino con
capacità 20 kWh, profilo orario appreso della casa (se completo), consumo della
combinazione Split e riserva del 15%. `nilan_mattina` resta per ora il ripiego:
l'apprendimento dell'istante in cui il FV torna sopra 400 W è ancora da fare.
Il recupero sotto il minimo prevale sempre sulla disponibilità energetica.

Per il calore ambiente la `10` richiede **solo Toshiba HEAT** e mantiene
`input_number.ecm_ventilazione_riscaldamento_ambiente` a 0. La CP continua a
essere arbitrata separatamente per ACS, umidità e ricambio. I test del 10/11
hanno misurato circa 500/530/600 W aggiuntivi per CP HEAT V2/V3/V4 senza
dimostrare un riscaldamento ambiente sufficiente. Le coppie CP+Split hanno oggi
soltanto W stimati per somma, non una resa incrementale misurata: non sono
selezionabili automaticamente finché prove comparative non dimostrano che il
calore aggiuntivo giustifica quei consumi.

La velocità Toshiba viene scelta fra E70/E80/E90 usando
`sensor.ecm_engine_migliore_caldo` e la tabella appresa (costo termico,
affidabilità e flag da confermare); il ripiego è V3 di giorno e V2 di notte.
Nella fascia NOTTE non supera V2. Una scelta resta attiva almeno 15 minuti, salvo
massimo o sicurezza. Dopo la finestra minima rivaluta ranking e trend separati
20/30/60 minuti delle zone in recupero; due trend non positivi rendono la resa
insufficiente e consentono di salire di velocità entro il limite di fascia.

### Tolleranza ai cali FV durante l'accumulo diurno

Dal commit HA `37fb5a3`, il sensore
`binary_sensor.ecm_inverno_accumulo_energia_sfavorevole` passa a ON dopo
5 minuti consecutivi con almeno una di queste condizioni: FV pari o
inferiore al consumo base, scarica oltre 250 W, importazione oltre 300 W.
Il rientro di tutte le misure azzera l'attesa; a sensore già ON, lo spegne.
Durante l'attesa resta il consenso all'accumulo già avviato. L'avvio usa
ancora i consensi FV/batteria stabili e richiede il sensore sfavorevole
su OFF. SOC al 15% o inferiore e dati energetici invalidi tolgono
subito il consenso diurno. Restano applicati il prelievo di rete stabile
e il massimo termico. Lo stop ordinario rispetta la permanenza della
velocità per 15 minuti; il Toshiba può continuare per recupero o anticipo.
La logica notturna è indipendente.

Per ripristinare, copiare `10_ecm_inverno.yaml` ed
`ecm_acs_adattiva.yaml` dalla directory
`/config/tmp/backup_ecm_accumulo_fv_20261202_sn7p__2i/` nei percorsi
originali, eseguire `check_config` e ricaricare template e automazioni.

### Letture mancanti durante il recupero Toshiba

Dal commit HA `bf30723` la 10 conserva richiesta, velocità e setpoint
per un recupero già attivo durante una mancanza di dati termici inferiore
a cinque minuti. Il sensore `binary_sensor.ecm_inverno_dati_termici_mancanti_stabili`
segnala la mancanza continua di almeno una lettura richiesta per cinque
minuti e fa rivalutare la 10. Il massimo termico rilevabile e l’uscita
inverno/AUTO interrompono subito la richiesta. WRITE può mantenere il
Toshiba già acceso con letture di zona parziali, se T10 è valido e le
letture disponibili sono sotto il limite WRITE. A dati validi torna il
calcolo normale.

Per ripristinare, copiare `10_ecm_inverno.yaml`, `00_nilan_write.yaml`
ed `ecm_zone_climate.yaml` da
`/config/tmp/backup_ecm_recupero_letture_20261203_owugvy_b/` ai percorsi
originali, validare e ricaricare template e automazioni.

### Ribasso notturno con temperatura esterna sotto 5 °C

Dal commit HA `f2ba1ee`, in fascia NOTTE la `10` richiede un campionamento
quando almeno una media a 10 minuti scende 0,5 °C sotto il proprio minimo
diurno effettivo, comprensivo dell'offset di assenza. La `07` usa il flusso
già presente se la Compact P ventila a V2 o superiore, oppure richiede CP
HEAT V2 se parte da OFF. Valgono le priorità della `07` per ACS e free cooling.

Il campione per la decisione viene dalla sonda pre-EGWK nel batch live.
Si raccolgono tre letture recenti dopo almeno tre minuti di ventilazione
reale. Le tre letture devono coprire almeno un minuto e avere un'escursione
entro 0,2 °C. La mediana sotto 5 °C riduce lo scarto notte da 1 a 0,5 °C
per il resto della fascia in corso. Da 5 °C vale lo scarto ordinario. Al
timeout di 20 minuti il tentativo termina con esito `scaduto` e vale lo
scarto ordinario. Il tentativo ha una chiave per notte in
`input_text.ecm_inverno_ribasso_notte`, condivisa fra `10` e `07`.

Con T min 20,2 °C e offset zero, la prova parte sotto 19,7 °C in zona
giorno o 19,2 °C in zona notte. Se la misura conferma il freddo, queste
diventano anche le soglie di avvio del recupero, che mira a 0,5 °C in più.
Nella traccia della `07` verificare `richiesta_ribasso_inv`,
`stabile_ribasso_inv` ed `esito_ribasso_inv`. Nella `10` verificare
`notte_ribasso_esito`, `minimo_zg` e `minimo_zn`.

Per il ripristino riprendere `07_ecm_ricambio_aria_minimo.yaml`,
`10_ecm_inverno.yaml` ed `ecm_helper.yaml` da
`/config/tmp/backup_ecm_ribasso_notte_20261203_d09omgj3/`. Eseguire
`check_config`, poi ricaricare `input_text` e `automation`.

### Velocità Toshiba nel recupero diurno

Dal commit HA `edef082`, la 10 sceglie V3 quando almeno una zona è in
recupero in fascia GIORNO. Si applicano il normale avvio in V1 e la
permanenza prevista. Per gli altri casi vale la selezione già in uso,
con massimo V2 in fascia NOTTE.

Per ripristinare, copiare il file da
`/config/tmp/backup_toshiba_v3_recupero_20261219_mtiz566v/10_ecm_inverno.yaml`
al percorso originale, eseguire `check_config` e ricaricare le automazioni.

### Avvio Toshiba a V1 fino a mandata sopra 40 °C

Dal commit HA `1df11ac`, ogni nuovo ciclo ambiente della `10` richiede V1
prima di accendere il Toshiba. WRITE verifica la velocità prima di inviare ON.
`input_boolean.ecm_toshiba_avvio_v1_attivo` mantiene questa fase. Con Toshiba
acceso, la prima misura numerica di `sensor.toshiba_temperatura_immissione`
pubblicata dopo l'avvio e strettamente superiore a 40 °C libera la velocità
ordinaria. Il superamento della soglia attiva la `10` subito; la verifica
periodica resta ogni minuto. Il valore 40,0 °C, i dati precedenti all'avvio
e la sonda indisponibile mantengono V1. Non è previsto uno sblocco a tempo.

Il passaggio salta la permanenza ordinaria dei 15 minuti e avvia una nuova
finestra di permanenza per la velocità selezionata. I successivi cali di
mandata non riarmano la fase durante lo stesso ciclo. Gli arresti ordinari
e di sicurezza continuano a operare e azzerano la fase all'arresto.

Ripristino dei due file da `/config/tmp/backup_ecm_avvio_v1_20261125.fKGPMN/`,
seguito da `check_config` e ricarica di `input_boolean` e `automation`.

### Modulazione del setpoint Toshiba dal 17/11

La `10` controlla ogni minuto ma adegua il setpoint per efficacia soltanto dopo
una finestra di 30 minuti. A un nuovo ciclo con
`sensor.ecm_toshiba_sonda_ambiente` valido parte dalla sonda +0,5 °C, arrotondata
al mezzo grado superiore e limitata a 29 °C. Se la sonda non è valida parte a
29 °C e arma `input_boolean.ecm_toshiba_attesa_sonda_iniziale`; al primo valore
valido passa una sola volta a sonda +0,5 °C, salva nuove temperature iniziali e
fa ripartire da zero i 30 minuti. Dopo questo primo aggancio il booleano resta
OFF per tutto il ciclo: una perdita successiva della sonda non cambia setpoint,
margine efficace o conteggio già maturato.

La finestra usa le medie zona a 10 minuti salvate nei due helper
`ecm_toshiba_modulazione_tg_inizio` e `_tn_inizio`. In recupero ogni zona ancora
agganciata deve crescere almeno 0,05 °C; in accumulo basta una delle due. Deve
anche risultare attivo il compressore (RPS > 0 oppure potenza media Toshiba 5
minuti > 150 W). Se la resa non basta, il setpoint sale di 0,5 °C fino
a 29 °C. Dal 09/12 (commit HA `da4cd95`), quando un intervallo di 30
minuti è efficace, prova −0,5 °C con sonda valida, rispettando sonda
+0,5 °C arrotondata per eccesso al mezzo grado e il minimo 18 °C.
Ogni variazione apre una nuova finestra di 30 minuti. Il minimo
registrato dai rialzi precedenti è fuori dalla decisione.

Backup della modifica del 09/12 in
`/config/tmp/backup_toshiba_discesa_20261209_29o0kz5f/10_ecm_inverno.yaml`.

Prima del commit `a6cc560` servivano due intervalli efficaci consecutivi
(60 minuti). La prova anticipata rimuove soltanto l'attesa del secondo:
invariati crescita minima, verifica compressore, rialzo se inefficace e
limiti di discesa. Backup precedente nel container:
`/tmp/backup_toshiba_ribasso_30m_20261125/10_ecm_inverno.yaml`.
Verifica del 25/11 alle 14:18: confronto strutturale YAML con originale,
sei scenari con i template HA (prima dei 30 minuti, primo intervallo
efficace, crescita insufficiente giorno/notte, compressore fermo, assenza
richiesta), `check_config` riuscito e reload `automation` HTTP 200.
Nessuna variazione ON/OFF delle automazioni; `10` e WRITE ON, Toshiba
SPENTO e nessun nuovo errore ECM nei log. Commit inviato a `main`.
Resta da osservare il primo ribasso naturale anticipato: questi controlli
non dimostrano ancora il suo beneficio termico/elettrico. La prova valuta
la crescita delle zone, non usa giri/W come obiettivo di ottimizzazione.

`input_number.toshiba_setpoint` è uno storage helper con passo 0,5 °C (ID storage
storico `toschiba_setpoint`); il ramo ambiente della WRITE confronta e inoltra
il valore effettivo invece del vecchio 29 °C fisso. Il batch legge anche il
proxy Toshiba `1999108 Id1`; il template stabile esposto alla `10` è
`sensor.ecm_toshiba_sonda_ambiente`. Verificato a macchina accesa che 28,5 e
28 °C vengono accettati; verificata anche la catena helper → WRITE → gateway e
il ripristino a 29 °C.

La temperatura dell'aria in uscita dallo Split, prima della distribuzione nei
condotti, è il sensore BLE `sensor.toshiba_temperatura_immissione` (unique ID
`t_A4C13834A616`). Il 18/11 è stato rinominato dal vecchio entity ID
`sensor.ble_temperature_mija_garage` tramite il registro ufficiale di HA; i
cinque riferimenti della Overview e quello di ECM v2 sono stati aggiornati.
Il recorder ha migrato senza discontinuità lo stesso `states_meta` 2513 e lo
stesso `statistics_meta` 201 al nuovo ID. Verifica in sola lettura: stati grezzi
dal 11/11 04:12 e statistiche orarie dal 14/12/2025; il nome visibile originale
può ancora contenere `MIJA GARAGE`, ma non è l'identità usata dalle dashboard.
Luca conferma che la sonda è fisicamente sulla mandata Toshiba da almeno circa
sei mesi e ha misurato tutta l'estate 2026: valori vicini a 1–3 °C possono quindi
essere mandata in COOL, non prova della vecchia collocazione in garage. La data
esatta dello spostamento resta da determinare prima di usare il tratto più
antico; ECM Engine non campiona ancora questa grandezza nel proprio database.

La prima osservazione del 17/11 ha evidenziato due casi di collaudo: il reload
degli helper rende temporaneamente indisponibili alcuni sensori e può azzerare
un latch, quindi durante futuri reload di `input_number`, `input_boolean` o
`template` sospendere la sola `10`, attendere il ritorno dei sensori e poi
riattivarla; inoltre una stringa `false` nella valutazione della resa era stata
interpretata male. Il commit `0f4b9ef` forza esplicitamente i booleani: un
intervallo 0,00/−0,02 °C non può più essere classificato efficace.

**Verifica:** leggere stato e `last_triggered` di `10` e WRITE, i tre helper
`ecm_inverno_recupero_*`, `ecm_inverno_accumulo_attivo`, la richiesta ambiente,
la velocità Toshiba e le macchine reali. La richiesta CP ambiente deve restare 0;
una CP attiva deve essere spiegata da ACS, umidità o ricambio. Controllare anche
W/ranking del motore, trend zona e nuovi errori nel log. Alla verifica serale
del 17/11: `10` e WRITE accese, nuovo helper di attesa OFF, richieste ambiente
OFF e Toshiba spento.

**Verifica in sola lettura del 25/11 alle 14:09–14:10:** `10`, WRITE e `07`
ON, ECM AUTO/INVERNO, motore online e zero avvisi. Lo storico HA delle ultime
24 ore mostra il setpoint helper da 23,5 °C alle 18:08 del 24/11 a 23 °C alle
19:09; il 25/11 da 22,5 °C alle 08:30 a 22 °C alle 09:30. Il timestamp della
finestra avanza ogni 30 minuti fino alle 10:30. Al controllo il setpoint letto
dalla macchina è 22 °C, Toshiba SPENTO dalle 10:55 e potenza circa 10 W.
Questi riscontri confermano l'attività della regolazione del setpoint e il
valore attuale ricevuto dalla macchina, non quantificano un risparmio elettrico
né validano tutti i rami del controllo. Restano da verificare la risalita per
resa insufficiente e il confronto kWh a comfort e condizioni comparabili;
la modulazione interna del compressore è distinta dal setpoint comandato da HA.

**Confronto giri/potenza del 25/11:** incrociati in sola lettura i cambi helper
degli ultimi sette giorni con le righe al minuto di `engine.db`, usando il
timestamp UTC reale. Per ciascun ribasso di 0,5 °C confrontare i 15 minuti
precedenti, i primi 15 successivi e i successivi 15; un ribasso all'avvio non
è un test di modulazione su macchina già in marcia. Alle 09:30 del 25/11,
22,5 → 22 °C: medie rispettivamente 57,4/50,9/34,9 rps e
1414,3/1008,6/886,1 W. Nessuno dei 45 campioni ha RPS zero; la zona giorno
passa da 20,21 a 20,30 °C e la notte da 20,26 a 20,34 °C nei 30 minuti dopo.
È quindi osservato un calo di giri e assorbimento con temperature ancora in
salita. Anche il 21/11 alle 18:52 c'è un piccolo calo nei primi 15 minuti
(55,6 → 54 rps, 1407,5 → 1365,1 W), mentre alcuni altri ribassi, per esempio
il 20/11 alle 09:30, sono seguiti da un aumento. Non attribuire causalmente
tutta la variazione al setpoint: cambiano carico termico, stato CP e talvolta
continuità del compressore. I confronti non dimostrano ancora risparmio kWh
complessivo a parità di comfort e meteo. Nessuna modifica live nell'analisi.

**Ripristino:** spegnere `automation.10_ecm_inverno` e verificare Toshiba OFF;
la `07` e la WRITE continuano ricambio/ACS. Il backup immediatamente precedente
alla modulazione è in `/tmp/backup_toshiba_modulazione_20261117_1748/`; i backup
dell'aggancio sonda e della conversione booleana sono rispettivamente in
`/tmp/backup_toshiba_sonda_ritardata_20261117_2215/` e
`/tmp/backup_toshiba_bool_20261117_2225/`. Il backup precedente della logica
invernale è in `/tmp/backup_ecm_inverno_corretto_20261110/`; quello precedente
al commit `4b1dff7` resta in `/config/tmp/backup_ecm_inverno_20261110/`. Dopo una
copia eseguire `check_config`, ricaricare `input_boolean`, `input_number`,
`input_datetime` e `automation`, lasciando la `10` spenta finché il ripristino
non è verificato.
