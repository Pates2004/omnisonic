# OmniSonic 🎧

OmniSonic is an accessible Windows desktop application for the
[OmniVoice](https://github.com/k2-fsa/OmniVoice) multilingual text-to-speech
engine. It provides voice cloning, voice design, automatic voice generation,
microphone recording, reusable private presets, and Polish/English interfaces.

## Najważniejsze funkcje / Highlights

- native wxPython interface designed for keyboard and NVDA use;
- voice cloning from WAV, FLAC, OGG, Opus, MP3, AIFF, AU, or CAF references,
  with optional ASR transcription;
- automatic and attribute-based voice design, including supported Chinese
  dialects and additional voice instructions;
- pause, resume, stop, recording, manual save, and configurable auto-save;
- preset creation in Clone and the manager, with rename, rebuild and delete;
- portable voice presets stored in the application's ignored `presets/` directory;
- full access to OmniVoice's generation and long-form audio parameters;
- optional fixed random seeds and in-memory reuse of an unchanged voice reference;
- lazy ASR loading to reduce startup time and memory use;
- Polish and English localization.

## Aktualizacje / Updates

`start_desktop.bat` checks the official GitHub `master` before opening the app.
An update is offered only when the latest push workflow for that exact commit
has passed **Quality checks**. The confirmation shows the version, revision,
date and up to ten recent commit summaries. **No** is the default. Declining,
being offline, a pending/failed CI run or a GitHub API limit keeps the current
installation usable; no update is installed silently.

Accepting downloads the immutable source revision, verifies the maintained-file
manifest and stages a transactional source update. Settings, presets, saved audio,
models, Python environments and the separate Local Launcher directory are never
replaced. Close any running OmniSonic instance first: the updater does not kill
generation or discard an unsaved recording. After installation a fresh launcher
process starts with the original arguments; changed dependencies go through the
normal runtime validation/repair. Only the previous source files needed for the
current rollback are retained. A successful new application start removes that
backup and the verified download staging; a failed/interrupted update retains
recovery data and checks it before executing the live launcher next time.
If that launch begins with first-run Settings, the backup stays until the next
successful start from an already configured profile. A settings dialog alone
must not trigger backup cleanup before runtime/main-window initialization.

Po polsku: przy starcie pojawi się pytanie o nową wersję z zielonymi testami,
z numerem wersji, rewizją, datą i listą ostatnich zmian. **Nie** jest domyślne.
Odmowa lub brak sieci nie blokują obecnej wersji. Aktualizowane są tylko pliki
programu, nie konfiguracja, presety, audio, modele ani Python. Najpierw zamknij
działające okna aplikacji. Po aktualizacji program uruchamia się ponownie;
kopia poprzednich źródeł i pliki pobierania są usuwane dopiero po udanym starcie.
Jeśli start zaczyna się od pierwszej konfiguracji, kopia pozostaje do następnego
poprawnego startu po konfiguracji — samo okno ustawień nie wystarcza do jej usunięcia.

ZIP installations need the shipped `update_manifest.json`; old packages without
it need one manual download of this version. Git checkouts must be clean, on
`master`, with the official origin and no custom hooks/filters or redirected Git
state. Local changes and unknown-file collisions are preserved and prevent an
automatic update. An update that changes the small bootstrap BAT itself requires
a manual new package, so a currently executing command script is never replaced.
To skip update checks for one session, set `OMNISONIC_SKIP_UPDATE=1` in that
session's environment. Maintenance commands such as `-SelfTest` and `-InstallOnly`
do not contact GitHub. Details and recovery: [source updates](docs/updates.md).

## Powtarzalność generacji / Generation repeatability

In **Advanced**, **Use a fixed random seed** lets you repeat the same generation
settings with a seed from 0 to 2147483647. It is off by default. The setting
applies to cloning, design, automatic generation, and separately to every batch
item, so queue order or retrying an item does not change its initial random seed.
Different devices, PyTorch/model versions, and nondeterministic kernels can still
produce different results. The setting follows **Remember AI settings**; resetting
AI settings switches it off. The application restores the previous random-number
generator states after each fixed-seed generation, including on error.

W zakładce **Zaawansowane** można włączyć stałe ziarno losowania (0–2147483647).
Domyślnie jest wyłączone. Dotyczy klonowania, projektowania, trybu automatycznego
i każdej pozycji kolejki osobno; kolejność plików i ponowienie pozycji nie zmieniają
jej ziarna. Identyczny wynik nie jest gwarantowany między różnym sprzętem,
wersjami modelu/PyTorcha ani przy niedeterministycznych operacjach. Ziarno podlega
opcji zapamiętywania ustawień AI; reset ustawień AI wyłącza stałe ziarno.

Consecutive generations from the same reference file can reuse its encoded
prompt. Only one detached CPU copy is kept in memory, never on disk. Changed
file contents, transcript, preprocessing or ASR/model settings invalidate it;
unloading the synthesis model or a failed/cancelled operation clears it.
Presets remain a separate, explicitly saved feature.

Przy kolejnych generacjach z tego samego pliku referencyjnego program może ponownie
użyć jego zakodowanej referencji. Przechowuje tylko jeden wpis w pamięci RAM, bez
zapisu na dysk i bez przetrzymywania modelu lub pamięci GPU. Zmiana treści pliku,
transkrypcji, przetwarzania wstępnego lub ustawień modeli unieważnia wpis.
Zwolnienie modelu albo nieudana/anulowana operacja również go czyści. Presety
nadal są zapisywane wyłącznie na wyraźne polecenie użytkownika.

## Wymagania sprzętowe / System requirements

- Windows 10 or newer;
- Windows PowerShell 5.1 (included with supported Windows versions);
- an x64 Python 3.10-3.13 installation is optional;
- a supported NVIDIA, AMD, or Intel GPU is recommended for practical generation speed;
- a working audio output device; microphone access is required only for recording.

The launcher selects and verifies one of four first-class acceleration profiles:

- NVIDIA GPU -> CUDA;
- supported AMD Radeon/Ryzen AI GPU on Windows 11 -> native Windows ROCm;
- supported Intel Arc/Core Ultra Arc GPU on Windows 11 -> XPU;
- everything else, or an explicit fallback -> CPU.

Auto selects the only eligible GPU, asks which device to use if there are
several, and uses CPU if none qualify. No GPU vendor has priority. The launcher
installs only the chosen profile. CUDA 12.6 is used for recognized older NVIDIA
architectures; other compatible NVIDIA cards use CUDA 12.8. The runtime verifies
the chosen device with a tensor and attention test. The tests do not guarantee
that a whole model fits in VRAM.
WAV, FLAC, OGG/Vorbis, OGG/Opus, AIFF, AU, and CAF are decoded by the bundled
audio stack without a separate FFmpeg installation. MP3 is supported by current
bundled builds as well; uncommon formats can use the fallback decoder and may
require [FFmpeg](https://ffmpeg.org/download.html) on `PATH`.

## Instalacja i uruchomienie / Install and run

The recommended one-click path is:

```text
start_desktop.bat
```

On a fresh installation the launcher offers two isolated modes: its own
portable Python 3.12.10 in `env/` (recommended), or `venv/` based on a compatible
system Python. It remembers the choice, installs the backend-specific PyTorch
build before the rest of the application, verifies dependencies and imports,
and executes a real accelerator matrix multiplication. A damaged environment is
repaired on the next launch.

Portable mode uses the official [CPython NuGet package](https://www.nuget.org/packages/python/3.12.10),
verified with SHA-256. It does not install Python globally or modify system PATH.
Unlike the former embedded ZIP, it supports pip's isolated package builds,
including ROCm's source package. The old `Cannot import 'setuptools.build_meta'`
error was a launcher bootstrap bug, not a missing HIP SDK. Updating the launcher
and retrying `start_desktop.bat -Mode Portable` repairs an incomplete installation;
there is no need to delete the whole application or replace a working system-Python setup.

The launcher isolates Python path/startup settings for its child processes, but
preserves pip proxy, certificate, index and security policies. It rejects pip
settings that redirect installation or select another interpreter, with an
actionable error instead of rebuilding the GPU runtime. If your pip policy
requires a virtual environment, use `-Mode System` with a compatible installed
Python or consult the person responsible for that policy; standalone portable
Python is not a venv, and the launcher does not silently disable this requirement.

After activating or relocating a managed environment, generated Python entry
points (including `pip.exe` and ROCm's `offload-arch.exe`) are checked and repaired
before accelerator validation. Only recognized package-owned wrappers and their
installation records are updated; native tools and the base system Python are
not rewritten. A successful check is remembered for that runtime path and helper
version, so a normal unchanged start does not rescan every installed file.
This is not a general-purpose environment packer: a system venv still needs its
base Python, and editable-package hooks can still refer to the original project
folder. Use `start_desktop.bat` and transfer user data with Power Switch rather
than assuming every installed console command is portable between computers.

Po polsku: launcher izoluje ścieżki i ustawienia startowe Pythona, ale zachowuje
zasady pip dotyczące sieci, certyfikatów i bezpieczeństwa. Ustawienia pip kierujące
instalację do innego katalogu lub Pythona powodują czytelny błąd, nie ponowną
instalację GPU. Jeśli pip wymaga venv, wybierz `-Mode System` ze zgodnym Pythonem
albo uzgodnij zmianę tej zasady; samodzielny Python portable nie jest venv.
Po zmianie lokalizacji środowiska launcher naprawia rozpoznane pliki uruchamiające
pakiety, w tym `pip.exe` i `offload-arch.exe`, przed testem GPU. Nie zmienia przy
tym systemowego Pythona. Wynik kontroli zapamiętuje, aby nie powtarzać pełnego
skanowania przy każdym starcie. To nie czyni dowolnego venv przenośnym między
komputerami: nadal potrzebuje on bazowego Pythona, a instalacja edytowalna może
odwoływać się do dawnego katalogu źródeł. Używaj `start_desktop.bat`; do przenoszenia
danych użytkownika służy Power Switch.

Regular launches check hardware, declared package versions, and a real accelerator
operation, but no longer import the entire application and run `pip check` before
starting it a second time. Full validation runs during installation, with
`-InstallOnly`, or once after installer inputs/hardware change. A stale marker alone
does not trigger a new download: a working runtime is validated and reused.

Read-only Python discovery has a 10-second deadline per candidate; runtime
checks have a 300-second deadline. Adjust them with `-DiscoveryTimeoutSeconds`
and `-ProbeTimeoutSeconds` when needed. A timed-out check stops only its owned
process tree, reports its phase and diagnostic logs, and does not automatically
reinstall packages or silently switch to CPU. These deadlines do not interrupt
package installation, downloads, or actual speech generation.

Po polsku: wykrywanie Pythona ma limit 10 sekund na kandydata, a kontrole
środowiska 300 sekund. Opcje `-DiscoveryTimeoutSeconds` i `-ProbeTimeoutSeconds`
pozwalają je zmienić. Przekroczenie limitu kończy tylko procesy danej kontroli,
z podaniem etapu i logów. Nie uruchamia automatycznie reinstalacji ani CPU.
Limity nie dotyczą pobierania, instalacji pakietów ani generowania mowy.

When OmniSonic needs to fetch an OmniVoice or Whisper model, its progress
window shows the download separately from loading the model into memory.
Installed model files are reused offline; the desktop accepts two verified
OmniVoice revisions with identical weights. Cancel stops the download worker;
the app reports a stalled download after three minutes without progress and
does not delete completed files when you retry. With progress windows disabled,
the download status is shown in the main window.

Po polsku: OmniSonic osobno pokazuje pobieranie modelu i wczytywanie do pamięci.
Jeśli pliki są już dostępne lokalnie, program nie potrzebuje sieci. Pobieranie
można anulować; po trzech minutach bez postępu pojawi się błąd z możliwością
ponowienia operacji bez kasowania ukończonych plików. Po wyłączeniu okien postępu
informacja o pobieraniu jest widoczna w głównym oknie.

AMD ROCm is enabled as a supported profile, including the Radeon 8060S; support
still depends on the GPU, Windows, and driver requirements in the backend matrix.
The installer supplies the profile's ROCm SDK Python packages inside its private
environment. Install a compatible AMD graphics driver as described in
[AMD's Windows installation guide](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/install/installryz/windows/install-pytorch.html).
A separate system-wide HIP SDK does not fix Python package-build isolation errors.

Runtime replacement is transactional. The launcher prepares and validates
`env.new/` or `venv.new/` before activating it, and keeps the previously working
runtime as `env.old/` or `venv.old/`. A failed staging install never replaces the
active environment.
An already existing `.old` backup is temporarily moved to a unique
`.retained-*` sibling, not erased before final-path validation. Failed activation
restores the original active runtime and its original backup whenever files are
not in use. Recovery obstacles report the exact retained locations; a cleanup
failure after successful validation is a warning, not a false installation failure.
These managed runtime backups are ignored by Git.

Po polsku: zastana kopia `.old` nie jest kasowana przed sprawdzeniem nowego
środowiska w docelowym miejscu. Na czas zamiany trafia do `.retained-*`.
Nieudana aktywacja przywraca wcześniejsze środowisko i jego kopię, o ile pliki
nie są używane. Przy przeszkodzie launcher podaje zachowane ścieżki odzyskiwania.
If a previous activation was interrupted between renames, the surviving `.old`
environment is retained for recovery rather than deleted. An unavailable or broken
system Python is treated as a repairable interpreter failure, not a fatal probe error.
Before modifying a runtime, OmniSonic checks whether another process is using
it and asks you to close that process. This also covers hidden desktop windows;
ordinary launches with an already valid runtime remain available.

A per-project lock prevents simultaneous launchers from modifying the same
runtime during preparation and startup. A second launcher reports that the
project is busy; it does not delete another launcher's staging environment.
The visible, foreground launcher retains this lock until the application exits.

The mode can be changed explicitly with `start_desktop.bat -Mode Portable` or
`start_desktop.bat -Mode System`. `start_desktop.bat -InstallOnly` installs and
validates everything without opening the desktop application.

Normal installations should leave backend selection on Auto. Overrides are
available for repair, testing, and mixed-GPU computers:

```text
start_desktop.bat -Backend Auto
start_desktop.bat -Backend CUDA
start_desktop.bat -Backend ROCm
start_desktop.bat -Backend XPU
start_desktop.bat -Backend CPU
```

The same values can be supplied through `OMNISONIC_BACKEND`. These are explicit
overrides for the current launch; old saved backend files are no longer used.
The CLI takes precedence over the environment variable. If a GPU fails the
test, you can retry it, choose another GPU, use CPU for this launch, or cancel.
A failed card does not hide the rest of the PyTorch device list. If another
device is available in the same build, you can try it without reinstalling.
A failed Windows inventory check does not trigger a CPU installation. When
Windows and PyTorch list a device under different names or cannot distinguish
identical cards, the launcher asks which PyTorch device to use. It never
infers a card from the order of the Windows list.
ROCm currently requires Python 3.12, so portable Python
3.12.10 is selected when a compatible system interpreter is unavailable.

To see why Auto chose a particular profile without updating or installing
anything, run this from the program folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\desktop_launcher.ps1 -HardwareOnly -Backend Auto
```

Leave off `-Backend Auto` to see the effect of an environment override.
The short report shows GPU names, driver versions and the reasons devices were
accepted or skipped; it does not change preferences or test PyTorch. The
supported RX 9060 XT is recognized with common Windows name decorations such as
`(TM)`. The RX 9060 without XT remains outside the bundled ROCm 7.2.1 profile.

Po polsku: jedna zgodna karta jest wybierana automatycznie. Przy kilku program
pyta o urządzenie, bez pierwszeństwa producenta. Nie instaluje pakietów dla
pozostałych kart. CPU włącza się automatycznie tylko przy braku zgodnych kart.
Jeśli wybrana karta nie przejdzie testu, można spróbować innej, wybrać CPU na
to uruchomienie albo anulować. Druga karta korzystająca z tego samego PyTorcha
nie wymaga reinstalacji. Tryb `-HardwareOnly` pokazuje karty i sterowniki
bez instalowania pakietów lub zapisywania ustawień.

When **Hide launcher console** is enabled, normal launches are handed off to
`pythonw.exe` so the console does not remain open with the application. The
launcher waits for the actual Python process to open an application window;
Windows virtual environments can first start a short-lived redirector process.
The GUI itself is not started with a hidden window style. Python exceptions,
startup/model-loading checkpoints and best-effort fatal traces are recorded in the ignored
`Workspace/launcher-logs/desktop-startup.log`. If the desktop quits before
opening or takes longer than three minutes, the launcher reports that path
instead of silently accepting the failed start. A failed hidden launch also
displays a standard Windows error dialog. If a launch with a hidden console
needs a GPU or Python choice, it opens a keyboard-accessible Windows dialog.
The console stays available during first-time installation. Restart OmniSonic
after changing this option.

The GUI is explicitly started with a normal window style even when its launcher
is hidden. This fixes an invisible first-run Settings window on portable Python;
it does not require replacing Python, reinstalling GPU packages, or disabling
the console-hiding preference.

Po polsku: ukrywana jest konsola launchera, nie okno aplikacji. Jawny normalny
styl okna naprawia niewidoczne ustawienia pierwszego uruchomienia na Pythonie
portable, bez wymiany Pythona i reinstalacji pakietów GPU.

The startup-window message is a handshake, not a lifetime/GPU health guarantee.
It can refer to the first-run Settings dialog before runtime imports and the
main frame. The launcher stops observing after that window survives its short
grace period. New logs identify the interpreter/source/package versions and
checkpoint imports, settings, splash, main window, event loop and model loading.
The timestamp/PID/backend header alone is written before application import.
Native fast-fail or external termination may still leave no Python traceback;
include the Windows Application error's faulting module/exception code and the
working/failing environment versions in that case. Python stream redirection
does not capture every native C stderr write.

Po polsku: potwierdzenie wykrycia okna nie oznacza, że model już działa ani że
proces nie zakończy się później. Może dotyczyć pierwszego okna ustawień. Log
zawiera teraz wersje i etapy startu; sam nagłówek PID/Python/backend nie wskazuje
przyczyny awarii. Przy zakończeniu bez tracebacka potrzebne mogą być moduł i kod
błędu z Podglądu zdarzeń Windows. Nie usuwaj środowiska lub presetów na podstawie
samej jednej linii logu.

If loading the AI model reports only `[Errno 2] No such file or directory`, the
short message does not identify the missing file. After reproducing the problem,
include the latest `Traceback (most recent call last)` block through the final
exception from `Workspace/launcher-logs/desktop-startup.log`, plus **Copy
diagnostics**. That log is written for hidden launcher starts; a visible/direct
start may instead print the traceback in its console. Installation validation
checks the runtime, not every model file subsequently fetched through Hugging
Face. Do not delete presets, settings or the model cache based only on this
generic error. Logs can contain local paths; review the excerpt before sharing.

Jeśli ładowanie modelu kończy się samym `[Errno 2] No such file or directory`,
prześlij ostatni fragment od `Traceback (most recent call last)` do końca wyjątku
z `Workspace/launcher-logs/desktop-startup.log` oraz wynik **Kopiuj diagnostykę**.
Ten log powstaje przy uruchamianiu z ukrytą konsolą; przy starcie bezpośrednim lub
z widoczną konsolą pełny błąd może być wypisany tylko w niej. Sam komunikat nie
uzasadnia usuwania środowiska, presetów ani pobranych modeli. Przed udostępnieniem
sprawdź fragment logu — może zawierać lokalne ścieżki.

The **System** settings tab shows the active backend, device, PyTorch/TorchAudio
versions, model-loading library versions, CUDA/HIP/XPU state, Python, OS, and RAM. **Copy diagnostics** places a
report suitable for a bug submission on the clipboard.

In **Settings > System > Playback output device**, choose physical speakers,
headphones, or a virtual cable. This applies to generated and reference audio,
not the microphone or other apps. On Windows, prefer the **Windows WASAPI**
entry for the desired output; it converts the sample rate in shared mode.
**System default** retains normal PortAudio routing. Choosing a new output
stops the current playback; the next play uses the new route. A missing saved
device is reported instead of falling back silently. Restart OmniSonic if a
device connected during the session is not yet listed.

Po polsku: **Ustawienia > System > Urządzenie wyjściowe odtwarzania** pozwala
wybrać głośniki, słuchawki lub kabel wirtualny (najlepiej wpis **Windows WASAPI**).
Wyjście obsługuje odsłuch syntezy i referencji, bez zmiany mikrofonu. Zapisanie
nowego wyboru zatrzymuje bieżący odsłuch; następne odtworzenie użyje nowego
wyjścia. Brak zapisanej karty wyświetli błąd. Jeśli nowa karta nie pojawia się
na liście, uruchom program ponownie.

**Settings > System > Microphone / recording input** independently selects the
microphone or virtual input for reference recordings. The saved choice applies
to the next recording; it does not change playback or the system defaults.
An unavailable saved input is reported without recording from another device.
**System default** retains the original default input behavior.

Po polsku: **Ustawienia > System > Mikrofon / urządzenie wejściowe** wybiera
mikrofon albo wejście wirtualne do nagrywania wzorca. Zmiana działa od następnego
nagrania i nie zmienia odsłuchu ani ustawień Windows. Jeśli wybrane wejście
jest niedostępne, program wyświetla błąd zamiast nagrywać z innego urządzenia.

Generated audio and microphone exports use the first free filename, e.g.
`generated.wav`, `generated1.wav`, `generated2.wav` or `record.wav`,
`record1.wav`. Save As recomputes the suggested name in the folder actually
chosen, including after a concurrent save. To intentionally replace an
existing file, enter its name explicitly and confirm the warning.
Enable **Remember the last Save As folder** to remember successful dialog
saves separately for results and recordings across restarts. Changing an
explicit folder in Settings resets that category's remembered location.
Direct autosave still uses the explicit folder from Settings.

Po polsku: wolna nazwa to np. `generated.wav`, `generated1.wav`,
`generated2.wav` albo `record.wav`, `record1.wav`. Program uzupełnia luki i nie
nadpisuje plików przy wyborze proponowanej nazwy. Opcja **Zapamiętuj ostatni
folder z okna Zapisz jako** zachowuje oddzielnie folder wyników i nagrań po
udanym zapisie, również po ponownym uruchomieniu. Zapis bez pytania nadal
korzysta z folderu podanego w ustawieniach.

Keyboard shortcuts can be edited on the **Keyboard shortcuts** settings tab.
Each command can be enabled independently, all shortcuts can be disabled with
one global checkbox, and the default assignments can be restored at any time.
`Ctrl+Shift+S` creates a preset from the reference audio currently loaded on
the **Voice Clone** tab and asks for its name.

**Help > Voice tag list** opens a selectable, read-only multiline field rather
than a static message box. Read it with the arrow keys, select/copy with
Ctrl+A/C, and close with Escape or **Close**. The field starts at the beginning
and follows the app's theme/font. Po polsku: **Pomoc > Lista znaczników głosu**
ma pole tylko do odczytu, po którym można poruszać się strzałkami i kopiować
tekst; Escape lub **Zamknij** wraca do poprzedniej kontrolki.

Closing an idle window explicitly releases OmniVoice, Whisper, reference caches
and audio buffers. Confirming close while an operation is running requests
cooperative cancellation and closes automatically after that operation finishes;
it does not forcibly interrupt native GPU work. If settings cannot be saved,
the window stays open and reports the error. Po polsku: potwierdzenie zamknięcia
w trakcie pracy anuluje zadanie i zamyka program po jego zakończeniu; trwająca
operacja GPU może jeszcze potrzebować czasu na powrót. Przy błędzie zapisu
ustawień okno pozostaje otwarte, zamiast udawać udane zamknięcie.

In the settings dialog, Enter activates **Save** and Escape cancels. Escape
closes immediately when nothing changed and asks before discarding unsaved
changes otherwise.
The **Appearance** tab previews the light and dark palettes immediately. The
chosen theme also colours the app's own settings, preset, shortcut and progress
windows. Native Windows file pickers and system message boxes continue to use
the operating system's appearance.
Changing preset display labels applies immediately and keeps the selected
cloning preset. Refreshing the list or adding another preset no longer resets
that selection; removing the selected preset returns to the new-audio option.

Manual setup:

```powershell
python -m venv venv
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install -e ".[desktop]"
venv\Scripts\python -m omnisonic.app
```

Manual pip setup uses normal dependency resolution and does not provide the
launcher's hardware-specific build selection. Use `start_desktop.bat` for the
supported universal Windows installation path. Binary backend versions and
official package sources are maintained only in `installer_backends.json`; the
project metadata no longer forces CUDA or any other binary PyTorch variant.

After installation, the `omnisonic` command is also available.

## Dane prywatne / Private data

### Batch text-to-speech

On **Batch processing**, use **Add files** or **Add folders** to select one or
many TXT/Markdown inputs or SRT/VTT subtitle files. Folder selection supports multiple folders at once;
subfolder scanning is optional. Duplicate paths are skipped. UTF-8 (with or
without BOM) and UTF-16 with BOM are supported; Markdown is read as plain text.
VTT subtitle files require UTF-8.
Binary documents such as PDF/DOCX and audio inputs are not treated as text.

**Custom** is the default voice-settings source. Choose Clone, Design, or
Automatic inside the batch tab. Custom Clone has its own preset selector, audio
file picker and optional reference transcript; its language and voice attribute
tags are independent of the other tabs. Selecting a preset disables the unused
audio/transcript fields. Changing the custom audio clears only its own old
transcript. Refreshing presets preserves the batch and Clone selections
independently; removing the selected preset returns that selector to new audio.
Custom inputs are session-only and do not change the Clone tab or its save-preset
shortcut. The text/subtitle queue remains the material to synthesize; the custom
audio is a voice reference, not an audio-to-audio conversion queue.

The original Clone, Design, and Automatic settings sources remain available;
these explicitly borrow voice/preset and language/instructions from their main
tabs. Advanced generation settings (including speed/duration and seed) are
shared in every batch mode. With Clone mode, the same reference prompt is
prepared once and reused for the whole batch. In Automatic/Design mode the
engine can choose a different voice for each file; use a cloned preset when
speaker consistency is required.

Po polsku: domyślne **Niestandardowe** pozwala ustawić głos bez przełączania się
do innych zakładek. Ma własny preset albo plik audio, tekst referencji, język i
znaczniki cech głosu. Wybór presetu wyłącza nieużywane pola audio i tekstu.
Zmiana tego audio czyści tylko jego tekst. Te ustawienia obowiązują w bieżącej
sesji; nie zmieniają Klonowania ani skrótu zapisu presetu. Nadal można świadomie
wybrać ustawienia z Klonowania, Projektowania lub trybu automatycznego.
Parametry z Zaawansowanych są wspólne. Nagranie służy jako wzorzec głosu,
a pliki TXT/Markdown/SRT/VTT w kolejce zawierają treść do wygenerowania.

**Process files** (or **Ctrl+G** while this tab is active) processes files in
sequence, keeping GPU memory use bounded. Each input produces a separate WAV
inside a new batch subfolder of the chosen output directory, along with
`batch_report.json`. Matching names from different folders do not overwrite one
another. Output files retain input basenames: `sentence.txt` becomes `sentence.wav`.
Only collisions add a suffix, such as `sentence (2).wav`; there is no automatic
number prefix. This explicit batch destination bypasses the single-file save prompts.
Saving a new generated-audio directory in Settings immediately updates the batch
destination, without restarting the app. Unrelated settings leave a manually
chosen batch directory unchanged. A running batch keeps its original destination;
the updated folder applies to the next batch.

**Preserve input folder structure** keeps each selected folder's name
and its subfolders inside the batch output, for example:
`Book/Chapter 1/part.txt` becomes `batch-.../Book/Chapter 1/part.wav`.
With multiple selected folders, each gets its own output tree. Individually
added files go directly into the batch directory. Duplicate folder or WAV names
get a numeric suffix instead of overwriting or merging unrelated inputs. If
selections overlap, a file is queued once using its first selection's origin.
Only folders containing queued text files are recreated; empty folders and
unrelated files are not copied. **Include subfolders** controls scanning, while
this new checkbox controls output layout and can be changed after scanning.
Both options are on by default. Disabling **Preserve input folder structure**
uses a flat output layout without excluding subfolder inputs or changing their
basenames. Folder paths pasted using Windows **Copy as path** may include a pair
of surrounding double quotes; the app removes that wrapper in both Settings and
the batch destination. Unmatched quotation marks are reported before generation.

Nazwy wyników odpowiadają plikom wejściowym: `zdanie.txt` daje `zdanie.wav`, także
bez zachowywania struktury folderów. Tylko kolizje wymagają dopisku, np.
`zdanie (2).wav`. Wyłączenie struktury nie wyłącza przeszukiwania podfolderów.
Można wkleić folder skopiowany z Windows opcją **Kopiuj jako ścieżkę** — para
cudzysłowów otaczających ścieżkę jest usuwana. Dotyczy to trybu masowego oraz
folderów nagrań i wygenerowanego audio w ustawieniach. Niedomknięte cudzysłowy
są zgłaszane przed rozpoczęciem generowania.

Bad files are reported and remaining files continue. Cancellation waits for the
current model call and keeps completed recordings. Retrying skips completed
queue entries; Delete/**Remove selected** only remove entries from the queue,
not source files or saved audio. The queue is session-only. Limits are 5000
files per queue and 5 MiB of text per file.

### Ścieżka lektorska z napisów / Narration from subtitles

Dodaj SRT lub VTT do **Przetwarzania masowego**, wybierz tryb głosu i uruchom
przetwarzanie przyciskiem albo **Ctrl+G**. Z każdego pliku napisów powstaje jeden
WAV mono, np. `film.srt` → `film.wav`, z ciszą od początku osi czasu i pomiędzy
wypowiedziami. Umieść ten WAV na początku filmu w edytorze audio lub wideo.
Wybrany folder wyjściowy i zachowanie struktury działają tak samo jak dla TXT.

Czas każdej pozycji napisów zastępuje ustawienia szybkości i długości pojedynczego
tekstu. Program przekazuje silnikowi docelową długość wypowiedzi, zachowując
ustawienia głosu, języka i ziarna losowania. Dla spójnego lektora użyj klonowania
z jedną referencją lub presetem. Bardzo krótkie przedziały mogą pogarszać wymowę;
wynik wymaga odsłuchu. Formatowanie i etykiety osób nie są czytane.

Błędne lub nakładające się pozycje oraz nagrania przekraczające swój przedział są
zgłaszane z numerem kolejnej pozycji w pliku. Program nie przycina wygenerowanej
mowy ani nie przesuwa kolejnych wypowiedzi. Popraw napisy i ponów przetwarzanie.
Anulowanie zachowuje wcześniejsze ukończone pliki; niedokończony plik napisów
jest generowany ponownie od pierwszej pozycji. Dalsze informacje otwiera polecenie
**Pomoc → Ścieżka lektorska z napisów**.

Add [SRT](https://www.loc.gov/preservation/digital/formats/fdd/fdd000569.shtml) or
[WebVTT](https://www.w3.org/TR/webvtt1/) through the existing batch controls.
Each subtitle file produces one mono WAV on its original timeline, with initial
silence and gaps between cues. Place it at time zero in the video editor. Cue
times override single-text speed/duration; other voice settings and optional
fixed seeds still apply. Use one cloned voice for consistent narration. The
engine attempts to fit each interval, but very short intervals can reduce speech
quality. The application never trims overflowing waveforms or shifts later cues.
Invalid/overlapping cues are reported rather than skipped. Cancellation preserves
finished files and discards an unfinished track. **Help → Narration from subtitles**
opens the usage details.

Limits / limity: 5 MiB per file, 20000 cues, 120 seconds per cue, 12-hour timeline
and the WAV container size limit. SRT accepts UTF-8 or UTF-16 with BOM; VTT requires
UTF-8. HLS timestamp maps and ASS/SSA files are not supported. Standard caption
formatting, WebVTT voice tags and recognized inline SRT styling are removed.

### Power Switch: transfer to another PC or change the GPU

Close OmniSonic, then run `power_switch.bat`. It needs only Windows PowerShell,
not an installed Python environment. The menu offers:

- **Change backend**: Auto, CUDA, ROCm, XPU, or CPU through the normal transactional
  installer. Settings, presets and audio stay in place. Failed repair does not
  replace the saved working Python/backend choice.
- **Export**: settings (including shortcuts), the entire `presets/` folder, and
  optionally saved audio from both configured audio directories.
- **Import**: restore an exported folder. Existing extra presets remain; matching
  files/settings are backed up before replacement.

Copy the whole export folder from `power-switch-backups/` to the destination PC,
then select Import there. Exports/backups contain private voice data and are
ignored by Git. They are never automatically deleted. Import verifies SHA-256,
rejects traversal paths and links/junctions, and rolls back failed file copies.

Profile import/export shares the launcher's project lock, preventing transfer
while another launcher or Power Switch is modifying this installation. Close
the application first, including an instance started with the installed
`omnisonic.exe` command. Backend switching delegates locking to the launcher.
Audio paths interpret Copy-as-path quotes, environment variables and `~`
home-directory shorthand consistently with the desktop.

Po polsku: import i eksport profilu korzystają z blokady projektu wspólnej
z launcherem. Nie nakładają się na uruchamianie ani drugi transfer. Najpierw
zamknij aplikację, również uruchomioną przez `omnisonic.exe`. Ścieżki audio
rozpoznają cudzysłowy, zmienne środowiskowe i skrót `~` do katalogu użytkownika.

Import remaps output folders to the destination user's actual Windows Documents
location: `OmniSonic/generated` and `OmniSonic/record`. Python, drivers, cached
models, temporary microphone references and old backend preferences are not
transferred. Use **Change backend -> Auto** after import, then start normally.
Model weights may need downloading on the destination PC.

```bat
power_switch.bat -Action Switch -Backend Auto
power_switch.bat -Action Export -IncludeAudio
power_switch.bat -Action Import -ProfilePath "D:\My OmniSonic profile"
```

See [the compatibility audit](docs/compatibility-audit.md) for the checked
OmniVoice revision, GUI feature coverage and hardware-test limitations.

Voice presets are stored in the portable `presets/` directory next to the
application. This makes it possible to move or back up the program together
with all saved voices. Settings are stored in `config/settings.json` next to
the program; temporary reference recordings use `config/temp/`. On the first
start after updating, existing user-profile settings (or the old root-level
`settings.json`) are copied once if the new file does not exist. The original
is retained; subsequent reads and writes use the portable configuration only.
The entire `config/` directory is ignored by Git. No other preset location is
scanned or migrated. The program folder must be writable.
The launcher Python preference also lives in `config/`; Power Switch does
not transfer those hardware-specific preferences to another PC.

**Automatically transcribe reference audio files** is disabled by default in
Settings. Enable it if selecting/pasting a new reference path or completing a
microphone recording should start Whisper automatically. The previous transcript
is cleared when the reference changes. You can instead use **Transcribe**
manually. This checkbox only controls proactive transcription on file selection;
the engine still needs a transcript when creating a voice prompt and obtains one
if you generate/save a preset with an empty reference-text field.
Existing saved checkbox choices are not changed by updates.
**Preload ASR** is a separate option and is disabled by default. When disabled,
Whisper loads on first use, not together with the synthesis model. Changing this
setting takes effect after reloading the model; it does not by itself unload an
already loaded Whisper.

Settings / System also has two independent, **default-off** memory options:

- **Release the Whisper model from memory after transcription** unloads Whisper
  immediately after recognition, including recognition during cloning/preset
  creation. The next transcription reloads it on the selected accelerator.
- **Release the OmniVoice model from memory after each operation** unloads the
  synthesis model after generation, preset creation or another operation using
  it. A batch keeps the model for the entire queue and releases it when the queue
  finishes or is cancelled. The next operation loads it automatically.

These options drop model weights from RAM/VRAM, rather than move them to CPU.
Downloaded files stay on disk and generated audio remains playable/saveable.
Errors and cancellation also trigger cleanup. Changes apply to the next
operation, without restarting. Reloading models adds latency. If only OmniVoice
release is enabled, Whisper can remain cached independently; transcribing while
OmniVoice is unloaded loads only Whisper. Manual model unloading releases both.
With both options off, the existing keep-models-loaded behavior is unchanged.
GPU runtime/BLAS workspaces can still occupy a small amount of memory after all
model weights are released; zero VRAM usage is not expected while the app runs.

Whisper handles audio longer than 30 seconds using timestamp-enabled long-form
generation, but only plain text is inserted into the reference field. It uses
the same PyTorch accelerator as synthesis, including AMD ROCm; whisper.cpp is
not a required dependency. For voice cloning, prefer a clean 3–10-second sample
(the engine warns about long prompts); a full transcript prevents trimming the
reference to avoid mismatching the audio and its text.

Voice presets contain derived voice tokens and may contain a reference
transcript. Treat them as private data. The complete `presets/` tree is ignored
by Git.

The **Voice Clone** tab has **Save preset**, using its loaded reference audio
and transcript and asking for a name, just like **Ctrl+Shift+S**. Its preset row
groups the selector, **Refresh** and **Save preset**, in that keyboard order.
The **Voice Presets** tab also has **Save preset**, with its own source audio
picker and transcript field, independent of Clone. Changing that source clears
its old transcript. An empty transcript lets the engine transcribe the source
when saving. The manager retains refresh, edit, delete and delete-all actions.
Delete works on either preset list and shows the configured warning;
Shift+Delete removes the selected preset without that warning. The new-file
entry in Clone is never deleted. Preset changes are blocked during generation,
recording or an unsaved microphone take. Editing can rename a preset, update its transcript, or
rebuild its voice data from a new source recording. The original audio path is
not embedded in a preset, so choosing a replacement file during editing is
optional.

Po polsku: w **Klonowaniu** przycisk **Zapisz preset** jest bezpośrednio po
**Odśwież** i korzysta z bieżącego pliku referencyjnego oraz jego tekstu.
Zakładka **Presety** ma drugi przycisk zapisu, własny wybór pliku i pole tekstu
nagrania. Zmiana pliku czyści tam poprzedni tekst; pusty tekst oznacza transkrypcję
przy zapisie. Skrót **Ctrl+Shift+S** nadal korzysta z pliku z **Klonowania**.
Delete i Shift+Delete działają także na liście
w tej zakładce; pozycja „Brak — użyj nowego pliku” jest pomijana. Zakładka
**Presety** nadal pozwala zarządzać, edytować i usuwać wszystkie presety.

Choosing replacement audio in the preset editor clears the previous transcript;
enter the new recording's text or leave it blank for Whisper. Clearing the
replacement path restores the original transcript for rename-only editing.

Generated and recorded WAV files default to
`Documents\OmniSonic\generated` and `Documents\OmniSonic\record`. Both folders
can be entered directly or selected with **Browse** in settings. The related
checkbox chooses between saving directly to that configured folder and asking
for a destination each time.

Microphone capture uses the device's native/default sample rate; the engine
resamples reference audio when needed. If recording or saving fails after samples
have been captured, they stay in memory: **Retry saving recording** (also Ctrl+R)
opens Save As. Cancelling or failing that retry keeps the samples. Closing the
program with an active or unsaved recording always asks before discarding it.
To continue without saving the take, choose **Program > Discard unsaved
recording...** and confirm. This discards only the in-memory microphone take;
it never deletes a loaded or saved audio file.

Po polsku: jeśli nie chcesz zachowywać niezapisanego nagrania, wybierz
**Program > Odrzuć niezapisane nagranie...** i potwierdź. Usuwana jest wyłącznie
bieżąca próbka z pamięci, nie pliki audio na dysku.

Recording and model operations cannot run simultaneously in the same window.
Each application session has its own temporary reference WAV, so another open
instance cannot overwrite or remove it. Temporary files from previous sessions
are not silently removed by the current one.

WAV files and presets are staged in unique temporary files beside their destination.
A failed or cancelled write does not replace an existing file. Automatic WAV
names are reserved before writing so separate application instances cannot pick
the same unused name. Manual Save As still opens if the configured output folder
is unavailable, allowing another location to be chosen.

Preset files are checked before inference, including token types, codebook count
and model vocabulary bounds. Invalid generated samples are rejected before audio
postprocessing can disguise NaN or infinite values as a successful recording.
Preset symbolic links and junctions are not accepted; copy the actual preset file
into the program's `presets` folder. Ordinary readable cloud placeholders are not
treated as links when scanning input folders. Partially failed preset deletion
refreshes both lists to reflect the files that remain.

### Text normalization

The optional **Normalize numbers in text** setting includes lightweight
`num2words` integer conversion, including Polish and English. Select an explicit
language in the voice tab; Auto is rejected for this option so Polish numbers
cannot accidentally be normalized using the engine's English heuristic. The
same check applies to every batch mode, without discarding previous audio.

The basic converter preserves decimals, dates, times, identifiers and inline
voice/pronunciation tags instead of reading their digit fragments as integers.
It is not a full grammar-aware normalizer. Unsupported languages and missing
dependencies produce an explicit error. Optional WeText normalization remains
available for English/Chinese when its native dependencies are installed;
the Windows launcher does not install that native stack automatically. With
normalization disabled, language selection and generation are unchanged.

CFG zero is accepted as the engine's no-guidance setting. Extreme generation
settings can produce poor or silent audio; silence-only results that become
empty during postprocessing are reported as errors, not saved as success.

## Development

```powershell
venv\Scripts\python -m pip install -e ".[desktop,dev]"
venv\Scripts\python -m ruff check omnisonic tests
venv\Scripts\python -m pytest
```

Fast tests for configuration, localization, validation, and operation state do
not require downloading the AI model:

```powershell
venv\Scripts\python -m unittest -v tests.test_desktop_logic
```

Model-dependent LoRA tests require `OMNIVOICE_TEST_MODEL_PATH` to point to a
local OmniVoice checkpoint.

`powershell -File tests/test_launcher.ps1` tests startup decisions without a GPU.
Add `-Portable` to download the official portable Python and build the small ROCm
source package that previously failed. This network regression also tests Python
after environment activation/renaming and starts both system-venv and portable
`pythonw.exe` in a controlled test. Disposable test artifacts go to
`D:\work\Trash\<checkout-directory-name>` and useful diagnostics to
`D:\work\Workspace\<checkout-directory-name>`. C: is used only if D: does not
exist; access failures do not select another drive. On non-Windows test hosts,
the equivalent test area is under the system temporary directory.
For a full standalone ROCm installation on a supported AMD device, run
`powershell -ExecutionPolicy Bypass -File tests/smoke_portable_amd.ps1`. It creates
an isolated Python and GPU runtime under the central project's
`Workspace/amd-portable-validation/`,
without replacing the application's `venv/`, `config/`, or presets.

The ready-mode child checks its actual Windows `STARTUPINFO`, so the portable
regression rejects `SW_HIDE` rather than accepting a PID marker alone. Optional
`tests.smoke_startup_window`, launched through `Start-DesktopGui` as its
`StartupModule`, checks native visibility of the real first-run Settings dialog
without a console, model loading, or writes to the user's configuration.

Optional `tests/smoke_accelerator_dialog.ps1` checks the native chooser used by
hidden launcher starts, including selection and cancellation, without starting
Python installation or GPU inference.

`tests/test_operation_dispatch.py` covers queued GUI completions, cancellation
dialogs and stale callbacks. `tests/test_demo_reference.py` covers web clone
options, error reporting, PCM clipping and long-reference Whisper calls without
loading model weights. These regressions also run in CI.
`tests/test_model_download.py` verifies cache fallback, progress, cancellation
and stalled/failed workers without network access. For the actual wx progress
window run `python -B -m tests.smoke_model_download_ui`; add `--network` to
download a tiny public checkpoint into a disposable isolated cache.

`tests/test_inference_validation.py` covers malformed presets and decoded audio;
`tests/test_playback.py` covers output routing and pause/resume timing, and
`tests/test_file_safety.py` covers microphone routing and recording recovery
without capturing live audio. `tests/test_ui_preferences.py` covers shortcut capture and localized input
validation. Optional `python -m tests.smoke_frame_lifecycle` and
`python -m tests.smoke_dialog_lifecycle` exercise actual wx modal/timer lifecycles
without loading a model or altering user settings.

`powershell -NoProfile -ExecutionPolicy Bypass -File tests/smoke_runtime_in_use.ps1`
optionally verifies protection against replacing an environment whose Python is
actually running. It starts short-lived hidden helpers and does not modify the
machine execution policy or replace the environments.

`python -B -m tests.smoke_normalization_ui` verifies real wx controls, Polish and
English messages, explicit-language checks, conversion and batch WAV writing
using synthetic synthesis. It requires the runtime dependencies but no model.
`python -B -m tests.smoke_subtitles_ui` checks the actual subtitle queue, Help,
Ctrl+G, all three voice modes, both locales and the saved WAV timeline using a
synthetic model. Fast subtitle regressions run with
`python -B -m unittest tests.test_subtitles tests.test_batch_subtitles`.
To exercise the actual subtitle worker with an offline cached model, generated
reference speech, fixed seed and waveform timing checks on real hardware:

```powershell
. .\project_materials.ps1
$testOutput = Join-ProjectMaterialPath (Get-Location).Path 'Workspace\subtitle-inference'
python -B -m tests.smoke_subtitle_inference --backend rocm --output $testOutput
```

Select CUDA, ROCm, XPU or CPU as appropriate and choose a new output directory.
The test never downloads missing models and keeps its synthetic speech and report
as diagnostic evidence.
For cached-model synthesis plus normalization, zero-CFG raw decoding, disabled
chunking and two-reference pairing on a real device, use:

```powershell
. .\project_materials.ps1
$testOutput = Join-ProjectMaterialPath (Get-Location).Path 'Workspace\input-smoke'
python -B -m tests.smoke_inference --backend rocm --output $testOutput --regression-inputs
```

Choose a new output directory for each test.

Optional real-device web regression (use a reference longer than 30 seconds):

```powershell
. .\project_materials.ps1
$testOutput = Join-ProjectMaterialPath (Get-Location).Path 'Workspace\web-smoke'
venv\Scripts\python -B tests/smoke_web_inference.py --backend rocm --reference long-test.wav --output $testOutput
```

This uses locally cached models, checks the web UI's registered clone/design
callbacks and shared generation queue, and writes only diagnostic output. Choose
a new output directory for each run. Use `tests/smoke_model_memory.py` with the
same arguments to verify repeated model release/reload on the selected hardware.

## Project structure

- `omnisonic/` — desktop application, configuration, localization, and UI state;
- `omnivoice/` — bundled upstream TTS engine, training, evaluation, and CLI tools;
- `langs/` — Polish and English desktop translations;
- `tests/` — lightweight desktop tests and optional model integration tests;
- `start_desktop.bat` / `desktop_launcher.ps1` — verified Windows launcher,
  Python bootstrap, installer, and repair entry point.
- `installer_backends.json` — the single source of truth for CUDA, ROCm, XPU,
  and CPU PyTorch builds and supported automatic hardware selection;
- `omnisonic/accelerator.py` — backend-neutral runtime selection, smoke tests,
  and diagnostics used by both the launcher and desktop application.

## Kontakt, zgłoszenia i wsparcie / Contact, feedback and support

Wybierz **Pomoc → Zgłoś błąd lub propozycję**, **Ustawienia → Kontakt** albo
domyślny skrót `Ctrl+F2`.
Wpisz temat i opis, a następnie wybierz sposób zgłoszenia:

- **Zgłoś na GitHubie** pokazuje publiczny podgląd bez adresu do odpowiedzi i logów.
  Potem otwiera formularz repozytorium. Zaloguj się i opublikuj zgłoszenie
  samodzielnie. Jeśli tekst nie wypełni się po zalogowaniu lub jest za długi,
  skopiuj tytuł i treść z podglądu, który pozostaje otwarty.
- **Wyślij e-mailem** nie wymaga konta GitHub. Po podglądzie otwiera szkic
  z tematem `[OmniSonic …]` w domyślnej poczcie. Opcjonalne logi możesz zapisać
  jako ZIP i dołączyć ręcznie. OmniSonic nie wysyła wiadomości za Ciebie.

Use **Help → Report a bug or suggestion**, **Settings → Contact**, or the
default `Ctrl+F2` shortcut. Enter a topic and description, then choose:

- **Report on GitHub** previews only public content, without the reply address
  or logs. It opens the repository's form for you to sign in and submit.
  If a long report or sign-in leaves fields empty, copy the title and body
  from the preview, which stays open.
- **Report by e-mail** works without a GitHub account. It opens an OmniSonic
  draft in your default mail app after review. Save a ZIP to attach selected
  logs manually. OmniSonic does not send the e-mail.

Administratorzy / Administrators: optional `config/support.json` in the program
folder can enable a separate **Send via configured server** button:

```json
{
  "endpoint_url": "https://example.com/omnisonic/report",
  "support_email": "support@example.com"
}
```

The relay receives a JSON POST with `app_name`, `app_version`, `language`,
`issue_type`, `sender_name`, `sender_email`, `subject`, `message`,
`created_utc`, and optional log ZIP in `attachments` (base64). A successful
response must acknowledge receipt with `{"ok": true}`. Do not distribute SMTP
passwords. The GitHub and e-mail buttons never use this relay.

Wsparcie jest całkowicie dobrowolne / Support is entirely optional:
[PayPal](https://paypal.me/shadowpates) or [Patreon](https://patreon.com/pates2004).
Both are available in **Help → Support the author** and **Settings → Contact**.
OmniSonic asks before opening the provider and does not process payments.
**Help → Supporters** shows the acknowledgements; names are only added by the
author with permission. / Program prosi o zgodę przed otwarciem serwisu i nie
obsługuje płatności. **Pomoc → Wspierający** otwiera podziękowania; nazwiska lub
pseudonimy dodaje tylko autor po uzyskaniu zgody.

## Credits and license

- OmniSonic desktop application: Pates2004;
- OmniVoice engine: Han Zhu and the
  [k2-fsa OmniVoice contributors](https://github.com/k2-fsa/OmniVoice).

Licensed under Apache-2.0. See [LICENSE](LICENSE).
