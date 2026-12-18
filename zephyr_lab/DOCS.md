# Zephyr Lab

Open a Markdown file such as `OBHAJOBA.md` and tap **Preview** in the bottom bar to read it with headings, tables and code blocks. Tap **Code** or press **Esc** to edit the same document. The reader includes unsaved changes and works on the local HTTP address as well as HTTPS. You can also long-press a Markdown file in Explorer and select **Show Formatted Markdown**.

Install the app on 64-bit Raspberry Pi Home Assistant OS. Installation downloads the editor, compilers, Zephyr sources and emulator. Allow several GB of free storage and time for the first installation. Start the app and open **Open Web UI**. The first start checks the compiler and QEMU in the background. Look for `PASS qemu_cortex_m3` in the app log.

On a phone, the editor opens above Bash with the file tree closed. Tap **Files** on the bottom bar to open the tree. Tap the Explorer icon on the left to fold it away again. On tablets the file tree opens beside the editor. An empty editor opens the Hello World source. Tap **Terminal**, **Problems** or **Output** on the bottom status bar to switch views or reopen the panel.

Long-press a project folder in Explorer (right-click with a mouse). **Build** saves the project's open edits and compiles it. **Run Last Build** immediately starts the last successful image built for that folder through this menu. **Build and Run** saves, compiles and starts QEMU if compilation succeeds. Watch the terminal below the editor. Tap **Stop** in the status bar to stop compilation or emulation. The Explorer toolbar also has a **Project Actions** button for touch devices.

Select the application folder containing `CMakeLists.txt`, or a folder inside it. Each exercise variant has its own build history. The editor uses the board specified by the exercise or prompts for one on first build. Use **Select Target Board** to change the selection. Menu builds are kept in `~/.cache/zephyr-lab-builds` and survive app updates.

Each new interactive Bash terminal activates the Zephyr Python environment. The prompt shows `(venv)`, and `echo "$VIRTUAL_ENV"` prints `/opt/venv`. Tap the shell prompt to type. The following commands build the course Hello World for Cortex-M3 and run it.

```bash
cd /config/workspace/zephyr-os-labs
west build -b qemu_cortex_m3 -d build/hello_m3 hello
west build -d build/hello_m3 -t run
```

After `Hello World!`, press **Ctrl+A**, then **X**, to exit QEMU. For the configuration exercise use `config` as the source and a separate build directory. For the x86 exercise use `qemu_x86`. For a clean rebuild add `-p always` to the build command.

Use the Explorer to open projects and edit files such as `hello/src/main.c` and `config/prj.conf`. Upload other project folders into the workspace using the editor. Keep source files when importing projects from another computer. Build again in a fresh directory to generate files for this environment.

Projects in `/config/workspace` live in this app's configuration volume. Editor preferences, extensions and the compiler check log reside under `/data/student`. Both locations persist across restarts and app updates. The starter labs are copied once. The pinned development tools live in `/opt`. Supported targets include `qemu_cortex_m0`, `qemu_cortex_m3` and `qemu_x86`. Run `zephyr-check qemu_cortex_m0 qemu_cortex_m3 qemu_x86` in the terminal for all three checks.

For a side-by-side view, open a file from Explorer, use **View → Editor Layout → Split Right**, then open the second file in the new group. Drag the divider to resize the two editors. Tap **Terminal** at the bottom to return to the shell and watch the build while both files stay visible.

The editor includes the Czech language pack. Use **Configure Display Language** in the command palette, select English or Czech, then reload the editor. The saved display language applies to the project menus, task messages and Markdown reader. Bash, compiler diagnostics and the running program keep their own output. Access the editor through the same authenticated Home Assistant connection you use from the tablet. Use HTTPS for full browser editor functionality.

Before updating or uninstalling, create a Home Assistant backup that includes Zephyr Lab. Keep a copy of the backup and its recovery key. To restore the saved projects and editor settings, restore the app from that backup in Home Assistant.
