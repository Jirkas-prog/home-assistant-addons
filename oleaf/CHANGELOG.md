# Changelog

## 0.9.0

- Add a Czech / English selector to the editor and project manager, with a saved browser preference.
- Localize dialogs, empty states, accessible labels, save and compilation status, dates, numbers and application errors.
- Preserve existing Czech profiles, appearance, folder settings, accounts and documents. Save pending edits and reopen the same project when changing language.
- Keep TeX sources, project names, compiler output and protocol values unchanged.
- Improve narrow-screen language controls and display feedback while importing projects and plugins.
- Bundle both languages locally so editing and compilation continue to work offline.

## 0.8.0

- Introduce the WorkFlow Angular design with a blue-gray background, lime action buttons, sharp corners and subtle diagonal accents.
- Show recent projects with a search field and the actual location of each project.
- Open existing folders in `/media` and `/share` directly without importing a ZIP archive.
- Add a folder browser with a default location, breadcrumb navigation, filtering and the option to create subfolders.
- Remember the default project folder for each workspace.
- Let users create a project in a selected shared folder or in the add-on’s private storage.
- Replace the browser’s generic prompts and confirmation boxes with O-Leaf dialogs.
- Standardize SVG icons, add file search and save the main TeX file selection with each project.
- Edit shared files in place and preserve their permissions. Compilation runs on a private copy under a separate UID.
- Validate mounted paths and symbolic links. Exclude internal data and links from exports.
- Wait for autosave to finish before switching files or projects.
- Update dependencies for ZIP uploads and HTTP requests.

## 0.7.0

- Open any project file in the left pane.
- Allow editing of UTF-8 text regardless of the file extension. Open large files and binary files in read-only mode.
- Display PDFs as continuously scrolling documents rendered locally by Poppler, independently of the compiled PDF in the right pane.
- Preview images directly and play audio and video in the built-in player.
- Show file information and a hexadecimal preview of the first few bytes for unknown binary formats. Users can download the unchanged original.
- Keep previews isolated by project, prevent unknown files from executing and enable **Save** only for text files.

## 0.6.0

- Add two-way navigation between source files and PDFs with SyncTeX.
- Click a source line to scroll to the corresponding location in the PDF and highlight it with a target marker.
- Click or tap the PDF to open the corresponding source file, highlight the line and move the cursor there.
- Follow `\\input` and `\\include` references when the source file is inside the project.
- On narrow screens, automatically open the pane that contains the result.
- Distinguish dragging to pan the PDF from clicking to navigate.
- Always generate a `.synctex.gz` map during compilation. Recompile older PDFs once to enable navigation.

## 0.5.0

- Fit the toolbar without scrollbars. Show text alongside icons when space allows and use icons with accessible names on phones.
- Add collapsible navigation that slides over the workspace on phones.
- Resize the editor and PDF panes using a mouse, touch or keyboard.
- Use the single arrows to restore the saved split. Use the double arrows to switch directly between a full-width editor and a full-width PDF.
- Remember separate layouts for narrow and wide screens.
- Give all cursors a dark center and a light, warm outline. Hide the cursor during touch input.
- Hide the compilation progress indicator when idle and resize the PDF as the pane width changes.
- Add layout tests and verify that the ZIP package uses the same source as the installation folder.

## 0.4.0

- Display all PDF pages in one continuously scrolling preview, replacing slow page-by-page bitmap switching.
- Prefetch adjacent pages on demand and cache rendered PDF pages on the server.
- Zoom the editor and PDF independently using buttons, `Ctrl` + mouse wheel or a pinch gesture.
- Style horizontal and vertical scrollbars in the editor and PDF viewer.
- Add custom cursors for normal use, links, text, dragging and unavailable actions.
- Scroll the PDF with the mouse wheel, scrollbars, touch gestures or mouse dragging.

## 0.3.0

- Store pinned files separately for each project in its metadata.
- Show a **Pinned files** section above the full file tree.
- Pin and unpin files directly in the tree or the pinned list using the pin icon.
- Keep pins when files are renamed. Remove affected pins when a file or folder is deleted.

## 0.2.0

- Load and validate the PDF automatically after compilation.
- Show live compilation progress and a full debug console at the bottom of the screen.
- Allow users to create and collapse subfolders.
- Add custom dropdown menus styled to match O-Leaf.
- Add settings for the theme, font, line wrapping and console height.
- Keep a styled scrollbar visible in the sidebar and support scrolling by dragging or touch.
- Add a responsive editor/PDF switch and open the preview automatically after compilation.
- Render PDF previews locally with Poppler. No browser PDF plugin or manual refresh is required.
- Add the ❧ symbol to the add-on logo and icon.

## 0.1.0

- Release the first working version of the editor.
- Support anonymous use and separate user workspaces.
- Import and export projects as ZIP archives and import plugins.
- Support XeLaTeX, BibLaTeX/Biber, PDF previews and compilation logs.
