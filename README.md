# Ready or Not – Mod Organizer 2 plugin

Full Ready or Not support for Mod Organizer 2, as a [basic_games](https://github.com/ModOrganizer2/modorganizer-basic_games) game plugin. Tested with MO2 2.5.2, the Steam version of the game and UE4SS 4.0.0.

*Español más abajo.*

## Install

1. Download the plugin: open [`game_readyornot.py`](game_readyornot.py) here on GitHub and click **Download raw file** (the arrow icon, top right of the file).
2. Close MO2.
3. Copy `game_readyornot.py` into `<MO2>\plugins\basic_games\games\`. If a file with that name is already there (newer MO2 versions ship a basic one), replace it.
4. Open MO2, create a new instance and pick **Ready or Not**.

You may need to copy it again after updating MO2.

## What it does

- **Installs most mod layouts** with no manual sorting: loose paks, `~mods`, `LogicMods`, UE4SS, Lua and C++ mods, ReShade, difficulty `.ini` files, audio `.bank` files, videos, the splash image, FOMOD and wrapper folders.
- **MO2 priority decides which pak wins.** Before launching, each mod's paks are moved into `~mods\mo2_NNNN`.
- **Steam is started for you.** If Steam is closed, the plugin opens it and waits until it is signed in; otherwise the game restarts itself through Steam, outside MO2, and crashes with UE4SS.
- **UE4SS works without Root Builder.** While you play, the `Binaries\Win64` files (including `ue4ss\Mods`) are placed in the game folder and removed afterwards. Logs and settings written there are kept in *Overwrite*. ReShade uses the same mechanism but has not been tested.
- **Warnings before launching** (in the MO2 log): UE4SS mods without UE4SS, paks copied by hand, mod.io mods, and game updates that may break audio, video or image mods.
- **Tidying:** UE4SS crash dumps in *Overwrite* are deleted (the newest two stay), and new UE4SS mods get an `enabled.txt` so they start.
- Per-profile saves and INI files.

The automatic features can be turned off in *Settings → Plugins → Ready or Not Support Plugin*.

## Installing UE4SS

UE4SS is installed like any other mod, with nothing to copy by hand:

1. Download the UE4SS zip from its [releases](https://github.com/UE4SS-RE/RE-UE4SS/releases) (tested with `UE4SS_v4.0.0.zip`).
2. In MO2, install the zip as a mod and enable it.
3. Launch the game from MO2.

If you already copied UE4SS into the game folder by hand, that copy keeps being used: remove it first if you want MO2 to manage UE4SS.

## Good to know

- A mod's root folder corresponds to `Ready Or Not\ReadyOrNot`.
- Launch the game from MO2.
- Paks you copied by hand into the game's `~mods` still load. Move them into MO2 so priority applies.
- A pak ending in `_P` always beats one without it, whatever the priority: that is an Unreal rule.
- If an archive offers several variants (without FOMOD), MO2 opens the manual installer: pick a folder there.
- Mods downloaded from the in-game menu (mod.io) are not managed by MO2.

## Modifying it

See [SETUP.md](SETUP.md).

## License

GPL-3.0. Ready or Not belongs to VOID Interactive.

---

## Español

*Para modificar el plugin, consulta [SETUP.md](SETUP.md#modificar-el-plugin).*

Soporte completo de Ready or Not para Mod Organizer 2, como plugin de [basic_games](https://github.com/ModOrganizer2/modorganizer-basic_games). Probado con MO2 2.5.2, la versión de Steam y UE4SS 4.0.0.

### Instalar

1. Descarga el plugin: abre [`game_readyornot.py`](game_readyornot.py) aquí en GitHub y pulsa **Download raw file** (el icono de flecha, arriba a la derecha del archivo).
2. Cierra MO2.
3. Copia `game_readyornot.py` en `<MO2>\plugins\basic_games\games\`. Si ya hay un archivo con ese nombre (versiones nuevas de MO2 traen uno básico), reemplázalo.
4. Abre MO2, crea una instancia nueva y elige **Ready or Not**.

Al actualizar MO2 puede que tengas que copiarlo de nuevo.

### Qué hace

- **Instala casi cualquier formato** sin acomodar nada a mano: paks sueltos, `~mods`, `LogicMods`, UE4SS, mods Lua y C++, ReShade, dificultades `.ini`, audio `.bank`, videos, la imagen de carga, FOMOD y carpetas envoltorio.
- **La prioridad de MO2 decide qué pak gana.** Antes de lanzar el juego, mueve los paks de cada mod a `~mods\mo2_NNNN`.
- **Steam se abre solo.** Si Steam está cerrado, el plugin lo abre y espera a que inicie sesión; si no, el juego se relanza por Steam, fuera de MO2, y se cae con UE4SS.
- **UE4SS funciona sin Root Builder.** Mientras juegas pone los archivos de `Binaries\Win64` en la carpeta del juego (incluidos los mods de `ue4ss\Mods`) y los quita al cerrar. Los logs y ajustes que se escriban ahí se guardan en *Overwrite*. ReShade usa el mismo mecanismo, pero no está probado.
- **Avisos antes de lanzar** (en el registro de MO2): mods UE4SS sin UE4SS, paks copiados a mano, mods de mod.io y actualizaciones del juego que pueden romper mods de audio, video o imágenes.
- **Limpieza:** los volcados de caída de UE4SS en *Overwrite* se borran (quedan los dos más nuevos) y los mods UE4SS nuevos reciben un `enabled.txt` para que arranquen.
- Partidas guardadas e INIs por perfil.

Las funciones automáticas se pueden apagar en *Ajustes → Plugins → Ready or Not Support Plugin*.

### Instalar UE4SS

UE4SS se instala como cualquier otro mod, sin copiar nada a mano:

1. Descarga el zip de UE4SS desde sus [releases](https://github.com/UE4SS-RE/RE-UE4SS/releases) (probado con `UE4SS_v4.0.0.zip`).
2. En MO2, instala el zip como un mod y actívalo.
3. Lanza el juego desde MO2.

Si ya copiaste UE4SS a mano en la carpeta del juego, esa copia sigue usándose: quítala primero si quieres que MO2 administre UE4SS.

### Conviene saber

- La raíz de cada mod corresponde a `Ready Or Not\ReadyOrNot`.
- Lanza el juego desde MO2.
- Los paks que copiaste a mano en `~mods` del juego siguen cargando. Muévelos a MO2 para que respeten la prioridad.
- Un pak terminado en `_P` siempre gana a uno que no lo tiene, sin importar la prioridad: es una regla de Unreal.
- Si un archivo trae varias variantes para elegir (sin FOMOD), MO2 abre el instalador manual: elige ahí una carpeta.
- Los mods bajados desde el menú del juego (mod.io) no los administra MO2.
