# Deye EMS — development guidance

Current Deye EMS release: **4.6.0**.

- Maintain an independently installable Home Assistant custom integration with a local engine. Runtime must not depend on EMHASS, auxiliary helpers or user automations.
- Preserve the engine contract documented in SPECIFICATION.md. Treat source mappings, safety settings, capacity and power ratings as private configuration. Do not change live settings as part of interface work.
- New installations start in observation while the wizard checks current measurements, plan and safeguards. Enable automatic control after a successful new installation only when all checks pass. Preserve existing modes on upgrades and respect a manual stop. Panel edits automatically pause active control and safely resume after completion or cancellation; a manual STOP is authoritative. Never automatically disable another controller.
- Preserve ownership checks, BMS restrictions, actual grid limits, telemetry freshness and fail-closed behavior. Distinguish a calculation, a service attempt, register readback and physical response.
- The summer PV allocator may reduce the total charging register only during the full adapted summer period. Persist its original independent limit before the first write; retain that original during planning, recheck measurements, respect external changes and restore the original before TOP BALANCE or normal handoff. Never claim a forecast is a hardware readback.
- Use total LOAD once. Optional receiver channels model the SoC forecast; do not add their energy or power a second time to total demand.
- Keep slow forecast and history requests outside the immediate control path. Preserve durable request accounting across restarts and configuration changes.
- Keep credentials in Home Assistant configuration. Never expose stored keys through status, diagnostics, plans, cache, logs or public files. A newly entered wizard key may exist only in transient form memory; clear it on completion, cancellation or disconnect.
- Use the native Home Assistant options flow for Solcast configuration. Opening or cancelling a wizard must not change the forecast source. Saving and disabling require explicit actions; do not prefetch a step that performs a write.
- Keep the interface simple, with muted pastel colors derived from the current HA theme and readable text and focus states in light and dark modes. Use the selected HA theme for the panel background, including the default dashboard view theme when the app uses the default theme. Embedded cards leave the dashboard background visible.
- Public documentation describes product behavior and synthetic validation. Keep deployment records, personal configuration, household telemetry and private audits outside the repository.
- Run meaningful checks for changed behavior. Build the standalone ZIP with build_release.py and verify published sources against the tested files. Describe publication and live deployment separately.
- Document non-obvious behavior as part of each code change. Explain why an invariant, safety check, ordering rule, or fallback exists where it is implemented. Keep affected comments and public documentation in sync with behavior, and avoid restating obvious code.
- For each release, keep the version in the README release label and repository layout description aligned with the integration manifest, and include it in the release commit title. Include the relevant version in commit titles that update the public file descriptions.
- Update the release marker in `.github/workflows/release.yml` with the manifest in every release commit. On GitHub, verify the marker and the release number in the last-change title for `.github/workflows`.
- GitHub release bodies contain only a Markdown link to the complete changelog at the corresponding immutable tag and `release-notes/<version>.md`. Marketplace/HACS displays those bodies in its update dialog; keep full Polish and English changelogs in the tagged file.

## Whole-repository consistency

After every change, give the maintainer a bullet list of the items changed and the relevant items reviewed that require no update. Report verification and publication status from observed results.

Before closing any fix or release, review the complete public repository for affected references, including code comments, README in both languages, INSTALL, MIGRATION, SPECIFICATION, TARIFFS, VALIDATION, preview, tests, Marketplace metadata and release notes. Update every affected file in the same work and verify the result on GitHub. Preserve accurate files as they are.

For each release, check that the manifest, backend and panel version and registration, package, release notes, AGENTS.md version marker, visible documentation version labels and release commit title agree. Verify the checks, published tag and asset, and the version actually loaded on the production instance. Preserve compatibility, saved settings and source mappings, and retain a rollback path. Report anything still pending or unverified.

For every change to behavior, compare the affected installation and troubleshooting instructions, source comments, examples, screenshot captions and GitHub descriptions against the same tested implementation. In particular, check that each screenshot shows the current message for its synthetic scenario. After publishing, open the rendered homepage in both languages and verify the affected instructions, image links, captions, and About description when it describes the changed feature.

Keep the GitHub repository homepage current after every public change. Verify the rendered README in both languages and the visible release label. Keep the homepage focused on product behavior, installation and user-facing links. Keep release workflow details out of the project overview.

When a public release changes visible EMS behavior or layout, update both languages of the GitHub README and replace the affected screenshots with captures of the released panel. Use the offline preview with synthetic data, the Technical panel style (`styl=techniczny`) and the `ios-dark-mode-blue-red` Home Assistant theme for every screenshot on the GitHub homepage. Use the same setup for updated EMS documentation images elsewhere on GitHub. Verify the rendered images, their captions and the release label on GitHub.

At each release, verify the explicit version on all four public repository-layout rows: custom_components/deye_ems, preview, release-notes, and tests. Verify the directory rows and current file descriptions on the GitHub homepage together.

For every public fix and release, review the full tree recursively, including file and directory descriptions visible on GitHub. Verify affected headings, version labels, links, code comments and last-change titles against the actual published state before reporting completion. Internal review belongs in the repository workflow, outside the user-facing homepage.

Review comments and docstrings recursively across all project files, including sources, tests, preview and automation. On each change, check affected explanations against the implemented behavior and update stale ones in the same commit. Comment where needed to explain reasoning, safety, ordering and compatibility. Do not add filler comments or comments to formats that do not support them.

Use MAJOR.MINOR.PATCH versioning for new releases without zero-padding. Bump MINOR and reset PATCH for backward-compatible, substantial engine changes. Use PATCH for smaller fixes. Preserve published tags and assets.

- Show engine messages and diagnostic reasons in plain Polish using the shared severity labels and tinted fields throughout the dashboard: green Info, orange Warning, red Error or Blocking. Historical normal stops are Info and protective stops record the warning at the event time. The latest stop is an expanded dated historical record, not a live alarm. Show age at the event and the recorded validity/status for each measurement. Keep actual current warnings independent of history. Keep raw identifiers out of displayed text. Use the same padding, border and typography in all sections, including history and tables. The idle message area is light blue. Clicking the message area opens the native Home Assistant entity dialog. Link values to the history of their own entities without visual underlining. Keep keyboard focus visible.

Use the full mode names Zero Export To Load and Zero Export To CT in all user-facing labels, messages, instructions and screenshot captions. LOAD, GRID and CT denote the physical output, port or meter when used on their own. Preserve stored topology identifiers.

When the standalone sidebar panel opens, keep the configured Home Assistant dashboard views in the top navigation with their order and user visibility. Use read-only dashboard configuration, keep the EMS route selected in the sidebar and never insert an EMS tab automatically. Verify both bars and navigation through an existing tab.

- Treat the top EMS navigation as part of the integration appearance. Keep saturated tab fills, readable labels, a distinct active state and visible keyboard focus. Center the tab strip within the available panel width at every viewport. On narrow screens retain horizontal scrolling and test both directions without shifting the strip off-center. Include the top navigation in Technical style screenshots. Standalone tabs must reset to the same panel origin and first-card gap; retain continuous anchor navigation for Lovelace. Keep only Technical view images in the current repository; preserve existing release tags and their archives.

- Every visible interface change must be checked in the actual rendered panel on desktop and phone, not only in markup or unit tests. Use representative widths around 1200 px, 412 px and 320 px; preserve the same hierarchy, typography, readable labels, accessible actions and usable forms. Long text must wrap or adapt without clipping or page-wide horizontal overflow; explicitly scrollable charts or navigation are the exception. Check the interaction in the affected section at both desktop and mobile widths. When presenting a new or significantly redesigned view for approval, provide both desktop and phone previews. Use synthetic data for public documentation; a requested preview with real installation data stays private and never enters the repository.

- Place essential section-specific information and current warnings immediately below the section heading, before tables, fields and detailed records. Omit repetitive explanations. Preserve historical status as informational rather than live alerts.

- Use the same Technical action-button geometry as the main Start/Stop control throughout all sections: 13px, 8 × 12px padding, 5px radius, one-pixel border and a consistent minimum height. Preserve meaningful primary/secondary, warning and disabled states. Data/history links, navigation and chart hit targets are not action buttons. Check narrow phone and desktop layouts.
