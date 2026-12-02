# Registrazioni Reolink sul mini PC

Ultima verifica: 2026-12-02 14:53 CET (menu registrazioni precedenti).

## Obiettivo e camere

Le sette camere esterne inviano **direttamente** al mini PC via FTPS gli eventi
persona e animale, senza usare Home Assistant per registrare. Sono esclusi
movimento generico, veicoli, timer e gli altri eventi dal calendario FTP.
Il tempo di registrazione dopo l'evento è 30 secondi. FTP è una copia
aggiuntiva: la riproduzione nell'app Reolink legge microSD o NVR, non i file
sul server FTP. [Spiegazione Reolink](https://support.reolink.com/articles/900000640366-Why-Can-t-I-Playback-Recordings-Saved-on-FTP-via-Reolink-App-or-Reolink-Client/).

| Camera | IP | Cartella in `/home/home/REOLINK` | microSD rilevata il 01/12 |
|---|---|---|---|
| Dietro | 192.168.1.16 | `Dietro` | No |
| Orto | 192.168.1.49 | `Orto` | No |
| Piscina | 192.168.1.73 | `Piscina` | No |
| Portico esterno | 192.168.1.96 | `Portico` | Sì, circa 118 GB |
| Campanello PoE | 192.168.1.59 | `Campanello` | Sì, circa 118 GB |
| Esterno Garage | 192.168.1.95 | `Esterno_Garage` | Sì, circa 118 GB |
| Fronte dx | 192.168.1.165 | `Fronte_dx` | No |

Luca ha confermato che una microSD è fisicamente inserita in tutte e sette.
`GetHddInfo` restituisce una lista vuota per le quattro segnate «No»: la camera
non le rileva. La LAN non distingue scheda guasta, contatti e slot. Reolink
consiglia estrazione/reinserimento **a camera spenta**, verifica della
compatibilità, prova in un lettore PC e con un'altra scheda; formattare solo
dopo aver salvato eventuali video da conservare.
[Diagnosi ufficiale](https://support.reolink.com/articles/360009712614-SD-Card-Can-Not-Detected-on-Reolink-Device/).

## Server FTPS e verifica

Il servizio Docker `reolink-ftp` usa il codice in `sorgenti/reolink-ftp/`,
distribuito in `/home/home/reolink-ftp/`. È in ascolto solo su
`192.168.1.100:2121`, con porte passive `50000–50019` e TLS obbligatorio per
controllo e dati. Non è stata aperta alcuna porta WAN sul box. Ogni camera
ha credenziali FTPS distinte e accesso limitato alla propria cartella.
Password, certificato e chiave sono solo in
`/home/home/.config/reolink-ftp/` (`700`, file privati); non copiarli nel repo
o nei log. Le credenziali delle camere sono state lette una volta dalla
configurazione di HA per configurare direttamente l'API Reolink; il servizio
FTP non ha accesso a HA né alle password delle camere.

Il server conserva al massimo 2 GiB di file **completati** per camera,
cancellando i più vecchi dopo ogni nuovo caricamento e all'avvio. Durante un
caricamento in corso il limite può essere superato temporaneamente; un file
singolo superiore a 2 GiB verrebbe eliminato appena completo.

Le sette API Reolink hanno confermato `enable=1`, `onlyFtps=1`, server/porta,
30 secondi, `AI_PEOPLE` e `AI_DOG_CAT` attivi tutta la settimana, tutti gli
altri tipi spenti. Il test FTPS integrato di ognuna ha restituito codice 200;
gli otto file di prova sono stati rimossi. Esterno Garage ha caricato un MP4
reale e una foto; alle 21:07 era presente anche un MP4 reale di Fronte dx.
Non è ancora stato osservato un evento reale per le altre cinque camere.

Controlli rapidi come `home`:

```bash
ssh home@192.168.1.100 'docker ps --filter name=reolink-ftp'
ssh home@192.168.1.100 'docker logs --tail 30 reolink-ftp'
ssh home@192.168.1.100 'find /home/home/REOLINK -type f -printf "%p %s bytes\n" | tail -30'
```

Per fermare la ricezione senza cancellare i video:
`ssh home@192.168.1.100 'cd /home/home/reolink-ftp && docker compose down'`.
Per un ripristino completo, disattivare anche FTP nelle sette camere via
app/Client o API e poi fermare il servizio. Non eliminare le cartelle prima
di aver deciso cosa conservare.

## Riproduzione nell'app e allarme HA

Al 01/12 la programmazione microSD **non è stata modificata**. Su varie
camere include ancora movimento generico e veicoli; sulle quattro con scheda
non rilevata la riproduzione nell'app non potrà mostrare nuovi clip della
camera finché la scheda non torna leggibile. Una richiesta di impostare anche
le microSD a soli persona/animale con 30 secondi è stata bloccata dalla
revisione automatica in attesa di autorizzazione esplicita, perché cambierebbe
gli eventi registrati sulle schede.

HA espone già sensori `binary_sensor` persona e animale attivi per tutte e
sette le camere. Un allarme HA può usarli per notifiche e altri attuatori
quando è inserito; modalità e azioni non erano ancora state decise alla
verifica. L'allarme sarebbe distinto dalla registrazione diretta via FTP.

## Dashboard Home Assistant

La dashboard Videosorveglianza (`reolink-camere`) ha le viste `dirette`,
`archivio`, `interne` e `archivio-interne`. I file sorgente sono in
`sorgenti/reolink-ftp/ha/`. L’Archivio mostra un’anteprima attuale della
camera fino a 140 px, con nome e pulsante di aggiornamento a destra. Le
quattro registrazioni più recenti restano visibili per data e ora. Il menu
a tendina nativo «Registrazioni precedenti» parte dalla quinta e apre il
video appena selezionato. L’icona appare quando il
tipo è classificato. Le anteprime vengono da `entity_picture` di Home
Assistant. Il video si apre dalla data e usa la copia H.264 in `_play/`
quando è pronta. La directory `/home/home/REOLINK` è montata in sola lettura
in `/media/REOLINK` nel container HA.

Le due viste interne includono le Reolink Divano `.72`, Garage `.76`,
Sottotetto `.198`, Camera Leo `.37`, Camera Ale `.184` e Cucina `.187`.
Le tre nuove integrazioni Home Assistant sono state aggiunte il 02/12.
Matrimoniale non collegata. L’archivio interno resta da attivare.
La vista Interne mostra anche tre Yi in diretta dalle entità video già
configurate: Corridoio, Lavanderia e Bagno. Sono le uniche Yi incluse in
Videosorveglianza. Archivio interne contiene le sei Reolink.

Per aggiornare la dashboard, copiare lo YAML in `/config/dashboards/` e i
JS in `/config/www/`. Aggiornare le versioni nel programma
`register_ha_resource.py` e registrarle via WebSocket dal container HA,
passando il token in stdin dal percorso privato di `home`. Usare
`verify_ha.py` allo stesso modo per controllare sorgenti delle anteprime,
accesso ai video e stato della notifica. Per ripristinare, distribuire i
file del commit precedente e aggiornare le versioni delle risorse.

### Attivazione dell’archivio interno

I file preparati per Divano, Garage e Sottotetto sono in
`/home/home/reolink-indoor-staging/`. Dopo l’ok al
riavvio FTPS, conservare copia privata di `accounts.json` e dei file del
servizio da sostituire. Copiare il nuovo `server.py` nell’albero di deploy,
preparare l’immagine con `docker compose build reolink-ftp`, quindi eseguire
`add_indoor_accounts.py --apply` per creare i tre account separati. Ricreare
solo `reolink-ftp` e verificare che parta e che le otto esterne continuino a
caricare. Configurare il target sulle tre interne passando i nomi
`Interno_Divano Interno_Garage Interno_Sottotetto` a `configure_cameras.py` e
gli account su stdin dal file privato. Verificare un caricamento e la
visibilità in HA per ogni camera prima di aggiungere il campo `folder`
alle rispettive voci della dashboard. In caso di problemi di avvio,
ripristinare insieme il precedente file degli account e la precedente
versione del servizio, conservando i clip ricevuti.

Per Camera Leo, Camera Ale e Cucina va verificata e preparata la ricezione
FTPS.
