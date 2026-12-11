# Label Generator v2.5
Run `docker compose up -d --build`, then open http://localhost:9000.
Projects are JSON files in ../projects, mounted at /projects. Back up that directory. Save explicitly before switching projects. CSV import appends labels. Select any preview to edit, duplicate or delete it. Use Mic {n}, start 1, end 8, step 1 to generate eight labels. {n:02} pads numbers; descending bounds also work. Multiple tokens share one counter. Export produces one 1-inch square page per nonempty label, 10pt Liberation Serif, 12pt line spacing, zero margins. Print at actual size. Preview is enlarged 2x; overlong lines are flagged, not resized. Install Liberation Serif on the Writer computer. No authentication: deploy only on a trusted network or behind authenticated reverse proxy. Concurrent edits to the same project use last save wins.


## v2.1 — Duplicate project
Open a project and click **Duplicate project** in the top toolbar. Enter a new name and confirm. The current editor contents (including unsaved changes) are saved under a new unique project ID and the copy becomes active. The original saved project is unchanged. Cancel leaves everything unchanged. Duplicate label still copies only the selected label. Existing JSON projects remain compatible. When upgrading, reuse your existing projects directory or bind mount.

## v2.2 — Bulk selection and undo
Use the checkboxes on previews to select labels independently of the active editor. Select all and Deselect all affect the entire current project. Delete selected asks for confirmation and removes the selected labels in one operation. Undo (Ctrl+Z, or Cmd+Z on macOS) restores the previous label state, including order and selection. Up to 50 changes are retained in memory; each generation, import, duplication or deletion is one change, and typing in a field is grouped until focus changes. Undo works after saving, but save again to persist the restored state. History resets when opening, creating or duplicating a project or refreshing the browser. Project names are not part of label undo. Structural edits clear bulk selection to avoid stale indexes. Existing projects and Docker configuration remain compatible.

## Version 2.3 — Layout templates

Select Top & Bottom (original) or Centered in the label editor. The setting applies to the entire project, live previews and ODT export. Centered places all nonempty lines together with equal vertical space above and below, including half-line offsets for odd counts. The page remains 1 × 1 inch with zero page margins, 10 pt Liberation Serif and 12 pt line height. Save the project to persist the template; duplication copies it. Undo reverses template changes. Older projects default to the original layout.

CLI: `python label_generator.py labels.csv labels.odt --template center`

## Version 2.4 — Bulk project deletion
Host port is now 9000; container port remains 8080. The bind mount is ../projects:/projects. Move or copy existing JSON files to the parent projects directory before starting. Stop the previous container first. Use sidebar checkboxes, Select all or Deselect all, then Delete selected projects. Confirm permanent deletion; label undo does not restore projects. Deleting the active project resets the editor; unsaved changes require additional confirmation. Other active projects remain open. Back up projects before deleting.

## Version 2.5 — Browser printing
Print labels opens the browser print dialog for all nonempty labels. Print selected labels prints only checked nonempty labels, in project order. Both use current unsaved edits and the active layout template. Ctrl+P prints all labels. Print CSS requests one 1 × 1 inch page per label, zero margins, 10 pt Liberation Serif and 12 pt line spacing. Set your printer to 1 × 1 inch stock, 100% scale, no margins and no headers/footers. Browser and printer driver may override CSS paper size; verify preview and measure a test print. Overlong text is clipped, not resized. ODT export remains unchanged. Host port 9000 and ../projects:/projects remain unchanged.
