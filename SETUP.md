# Modifying the plugin

*Español más abajo.*

## What you need

- Windows, Ready or Not and Mod Organizer 2 (developed on 2.5.2).
- A text editor.

Nothing to compile and no Python to install: MO2 runs `game_readyornot.py` with its own Python (3.12 in 2.5.2). `mobase` and `PyQt6` come with MO2, so the file cannot be run on its own.

## Edit and test

1. Close MO2.
2. Copy your edited `game_readyornot.py` into `<MO2>\plugins\basic_games\games\`.
3. Open MO2. Use a separate test instance so your real mod setup is not touched.
4. Install a mod, launch the game, close it, and check the result.

To launch straight from a terminal, with MO2 closed (replace `MyTestInstance`):

```powershell
.\ModOrganizer.exe -i MyTestInstance run -e "Ready or Not"
```

**Errors** show up in MO2's log panel and in `mo_interface.log`, inside the `logs` folder of the instance. The plugin's own messages start with `Ready or Not:`. If the game is missing from the instance list, the file failed to load: look in that log.

## How the code is organised

Everything is in `game_readyornot.py`, in this order.

| Section | Name | What it does |
|---|---|---|
| Mod layout | `route_files` | Takes the file list of a mod and returns where each file goes under `<game>\ReadyOrNot`, or `None` if it cannot decide |
| | `_route_one` | The rules for a single file. Their order matters |
| | `_ue4ss_mod_dirs`, `_proxy_dirs` | Detect Lua/C++ UE4SS mods and DLL tools |
| | `is_identity` | True if nothing needs to move |
| Disk helpers | `normalize_mod_folder` | Rearranges an already installed mod (FOMOD installs skip the checker) |
| Pak load order | `apply_pak_order` | Moves paks into `~mods\mo2_NNNN` so MO2 priority wins |
| Steam | `ensure_steam` | Starts Steam if it is closed and waits for it to be signed in |
| Checks and tidying | `ue4ss_mods_without_ue4ss`, `manual_paks`, `game_update`, `prune_crash_dumps`, `enable_new_ue4ss_mods`, `modio_mods` | Each one only reads or tidies; `_warn_problems` and the MO2 events call them and write the log |
| DLL deployment | `Deployer.deploy` | Hard-links (or copies) `Binaries\Win64` files into the game folder, never over real files |
| | `Deployer.cleanup` | Removes them and moves anything written there to *Overwrite* |
| MO2 integration | `ReadyOrNotModDataChecker` | Tells MO2's installer whether an archive is valid, fixable or not, and fixes it |
| | `ReadyOrNotGame` | Game data, executables, settings and MO2 events |

When you launch the game, `_on_about_to_run` orders the paks and deploys the DLL files. `_on_finished_run` cleans up. `_on_ui_ready` cleans up leftovers if MO2 was closed mid game.

`Deployer` keeps a list of what it placed in `readyornot_deployed.json`, in the instance folder.

## Common changes

| To... | Change |
|---|---|
| Recognise a new folder name in archives | `_ANCHORS` |
| Place a loose game file by extension or name | `_LOOSE_SUFFIXES`, `_LOOSE_NAMES` |
| Support another proxy DLL | `_PROXY_DLLS` |
| Treat another file type as part of a pak | `_PAK_SUFFIXES` |
| Add a placement rule | `_route_one` |
| Support another executable name | `_SHIPPING` |
| Add an on/off option | `settings()`, then read it with `_enabled()` |
| Change the Steam start-up | `ensure_steam` |

## Rules worth keeping

- Never overwrite or delete a file that was already in the game folder.
- A failure while preparing mods must not stop the game from starting.
- If a layout is ambiguous, return `None` and let the user choose.
- Log through `_log`: non-ASCII text crashes `qInfo`/`qWarning`.

There is no automated test suite. After a change, check at least: installing a plain pak mod, installing UE4SS, which of two conflicting mods wins, and that the game folder is clean after closing the game.

## Build the release zip

Change `Version` in `ReadyOrNotGame`, then run this from the repository folder:

```powershell
$version = "1.0.0"
New-Item -ItemType Directory -Force dist\stage\plugins\basic_games\games, dist\stage\licenses | Out-Null
Copy-Item game_readyornot.py dist\stage\plugins\basic_games\games\
Copy-Item LICENSE dist\stage\licenses\Ready-or-Not-MO2-Plugin-LICENSE.txt
Compress-Archive -Path dist\stage\* -DestinationPath "dist\Ready-or-Not-MO2-Plugin-$version.zip" -Force
```

---

# Modificar el plugin

## Qué necesitas

- Windows, Ready or Not y Mod Organizer 2 (desarrollado en 2.5.2).
- Un editor de texto.

No hay que compilar ni instalar Python: MO2 ejecuta `game_readyornot.py` con su propio Python (3.12 en 2.5.2). `mobase` y `PyQt6` vienen con MO2, así que el archivo no se puede ejecutar por sí solo.

## Editar y probar

1. Cierra MO2.
2. Copia tu `game_readyornot.py` editado en `<MO2>\plugins\basic_games\games\`.
3. Abre MO2. Usa una instancia de prueba aparte para no tocar tus mods reales.
4. Instala un mod, lanza el juego, ciérralo y revisa el resultado.

Para lanzar desde una terminal, con MO2 cerrado (cambia `MyTestInstance`):

```powershell
.\ModOrganizer.exe -i MyTestInstance run -e "Ready or Not"
```

**Los errores** salen en el panel de registro de MO2 y en `mo_interface.log`, dentro de la carpeta `logs` de la instancia. Los mensajes del plugin empiezan con `Ready or Not:`. Si el juego no aparece en la lista de instancias, el archivo no cargó: revisa ese registro.

## Cómo está organizado el código

Todo está en `game_readyornot.py`, en este orden.

| Sección | Nombre | Qué hace |
|---|---|---|
| Estructura del mod | `route_files` | Recibe la lista de archivos de un mod y devuelve dónde va cada uno bajo `<juego>\ReadyOrNot`, o `None` si no puede decidirlo |
| | `_route_one` | Las reglas para un archivo. El orden importa |
| | `_ue4ss_mod_dirs`, `_proxy_dirs` | Detectan mods Lua/C++ de UE4SS y herramientas DLL |
| | `is_identity` | Verdadero si no hay que mover nada |
| Utilidades de disco | `normalize_mod_folder` | Reacomoda un mod ya instalado (las instalaciones FOMOD se saltan el comprobador) |
| Orden de paks | `apply_pak_order` | Mueve los paks a `~mods\mo2_NNNN` para que gane la prioridad de MO2 |
| Steam | `ensure_steam` | Abre Steam si está cerrado y espera a que inicie sesión |
| Comprobaciones y limpieza | `ue4ss_mods_without_ue4ss`, `manual_paks`, `game_update`, `prune_crash_dumps`, `enable_new_ue4ss_mods`, `modio_mods` | Cada una solo lee o limpia; `_warn_problems` y los eventos de MO2 las llaman y escriben el registro |
| Despliegue de DLL | `Deployer.deploy` | Enlaza (o copia) los archivos de `Binaries\Win64` en la carpeta del juego, sin pisar archivos reales |
| | `Deployer.cleanup` | Los quita y mueve a *Overwrite* lo que se haya escrito ahí |
| Integración con MO2 | `ReadyOrNotModDataChecker` | Le dice al instalador si un archivo es válido, corregible o no, y lo corrige |
| | `ReadyOrNotGame` | Datos del juego, ejecutables, ajustes y eventos de MO2 |

Al lanzar el juego, `_on_about_to_run` ordena los paks y despliega las DLL. `_on_finished_run` limpia. `_on_ui_ready` limpia restos si MO2 se cerró a media partida.

`Deployer` anota lo que colocó en `readyornot_deployed.json`, en la carpeta de la instancia.

## Cambios comunes

| Para... | Toca |
|---|---|
| Reconocer otro nombre de carpeta en los archivos | `_ANCHORS` |
| Colocar un archivo suelto por extensión o nombre | `_LOOSE_SUFFIXES`, `_LOOSE_NAMES` |
| Soportar otra DLL proxy | `_PROXY_DLLS` |
| Tratar otro tipo de archivo como parte de un pak | `_PAK_SUFFIXES` |
| Añadir una regla de colocación | `_route_one` |
| Soportar otro nombre de ejecutable | `_SHIPPING` |
| Añadir una opción de activar/desactivar | `settings()`, y léela con `_enabled()` |
| Cambiar el arranque de Steam | `ensure_steam` |

## Reglas que conviene mantener

- Nunca sobrescribir ni borrar un archivo que ya estaba en la carpeta del juego.
- Un fallo al preparar los mods no debe impedir que el juego arranque.
- Si la estructura es ambigua, devolver `None` y dejar que elija el usuario.
- Registrar con `_log`: el texto no ASCII rompe `qInfo`/`qWarning`.

No hay pruebas automáticas. Tras un cambio, comprueba al menos: instalar un pak simple, instalar UE4SS, cuál de dos mods en conflicto gana y que la carpeta del juego queda limpia al cerrar.

## Armar el zip de la release

Cambia `Version` en `ReadyOrNotGame` y ejecuta los comandos de [Build the release zip](#build-the-release-zip) desde la carpeta del repositorio.
