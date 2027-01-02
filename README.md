[简体中文](README.zh-CN.md)

![Verid by TechABJ](docs/images/brand.svg)

# Verid 0.1.18

[Download the current v0.1.18 release](https://github.com/Zeruik/verid/releases/tag/v0.1.18). The filenames below match this release. [Previous v0.1.17](https://github.com/Zeruik/verid/releases/tag/v0.1.17) remains available for earlier archives and program rollback; rollback does not downgrade data.

0.1.18 CLI · [Recheck synthetic sample counts and charts](docs/SAMPLE-REVIEW.md). This command is not available in 0.1.17.

**0.1.17** · [Local two-claim review](docs/LINEAGE.md). Choose source and numbers separately. Reapprove originals in Audit. Plaintext is linkable. Restricted profile only, third-party RDF interoperability unverified.

[Compare two tables and audit interrupted verification](docs/REVIEW-WALKTHROUGH.md). Inspect denominators in six orders. Opt in to local ZIP verification logs. Missing endings leave the outcome unknown.

[Minimal measurement review](docs/COLUMN.md#minimal-measurement-review) lets you disclose selected flags without embedding originals. Not included in 0.1.14. Even the digest is sensitive.

[Compare one or two minimal disclosures offline](docs/COLUMN.md). Check what another export adds before deciding whether to disclose it. An independent Python checker needs no Verid installation. Full replay requires separate permission and an unencrypted package. Both records and digests may be linkable.

[Review branches](docs/COLUMN.md#revision-branches--审阅修订分支) · During re-review, links are off by default. Choose a minimal link or private event snapshot, save the revised package separately, then approve the link preview. In Audit, select AB and AC for siblings, add CD for the next generation and supply independently retained link hashes. Only authorized packages are replayed. Replacing files clears permission. The viewer refuses cycles, conflicting versions and disconnected histories. Local events cannot prove issuance, completeness or current permission.

[Review a revised measurement against a prior package](docs/COLUMN.md#renewal).

[Private measurement packages](docs/COLUMN.md) include two complete synthetic originals, unused cells and metadata, calibration CSV and derived results.

**Before downloading** review both full originals, including unused columns and metadata. Confirm the scope, then approve the local download. The unencrypted JSON preserves embedded paths. Its hashes and exact results can link studies. Offline replay cannot establish current permission, calibration authenticity or scientific validity. Withdrawing a claim cannot recall a download.

**Before upgrading** keep a separate backup. Rollback switches programs only. Version 0.1.14 replays individual v1 measurement packages but cannot read minimal records or newer study archives. Use absolute paths after rollback. Retain the newer reader and originals.

[Check two sources by key](docs/COLUMN.md) from the evidence graph. Equal averages can conceal swapped measurements. Inspect both pinned claims and review physical units before approving conversion. Variance uses the squared scale. Preview and approve a local JSON report only for two current, active claims. Recipients need a separate digest, permission for both synthetic originals and explicit approval for replay. Exact values and row positions are linkable. Replay cannot establish identity, scientific validity or current permissions. Withdrawal cannot recall copies.

[Compare several claims on one table](docs/COLUMN.md) in the evidence graph. Inspect conflicts, missing values and withdrawn history locally. Choose one eligible claim, review the exact JSON and approve its download. In a separate workspace use Event history → Verify comparison report with a separately obtained digest and two authorized synthetic originals. Exact values and row positions can link studies. Replay cannot establish current authorization, withdrawal, identity or scientific validity.

[Compare a recorded statistic across source versions](docs/COLUMN.md). Choose an optional stable key, inspect additions, removals and changed pairs, then approve a local JSON report. Run `check-impact` with both separately authorized synthetic originals. A matching key cannot prove sample identity. Exact results may be linkable.

[Verified backups, missing events and rollback to a separate historical copy](docs/RECOVERY.md)

[Record a statistical claim in the evidence graph](docs/COLUMN.md). Reopen a source version, inspect its rows and recompute. Conflicting claims stay visible. Withdrawal retains the audit trail.

**Back up before recording.** Versions through 0.1.6 cannot read the statistical events introduced in 0.1.7. Restore the pre-recording backup into a fresh folder for rollback. A full study archive includes withdrawn records and original files.

[Recompute a mean, sample variance or population variance from a synthetic CSV or XLSX column](docs/COLUMN.md). Review every disclosed value before saving. Optional original-file verification is available in the CLI.

[Check one synthetic claim in another workspace](docs/CLAIM-TRANSFER.md). Includes two complete synthetic files. No merge or anonymity guarantee.

[Trace a synthetic study and verify a local summary offline](docs/SUMMARY.md). Ranges are the default. Exact counts require opt-in. Assess small groups and links across versions before sharing. Neither mode guarantees anonymity.

[Verification receipts](docs/DIAGNOSTICS.md) · Run `python -I -B launch.py verify study.zip --receipt`. Open the resulting JSON in Event history to inspect timings and failures locally. Add `--replay` only to approve isolated replay. The viewer never runs attachments. A receipt is unsigned.

[Download v0.1.18](https://github.com/Zeruik/verid/releases/tag/v0.1.18) · [Windows setup reference (0.1.17 filenames)](docs/WINDOWS.md) · [Linux installation](docs/LINUX.md)

A local workbench for tracing a research claim to its source, input table, code, environment and computed output. Each approved run has an ID, exact fractions and hashes. Revisions preserve original files and previous judgments. **A numerical match cannot establish the authenticity of a study.**

![Verid showing a claimed difference of three and a computed difference of two](docs/images/review-en.png)

## Try the synthetic study

Use CPython 3.11 or newer on Windows x64 or Linux x86-64. Verid needs no external Python packages, model key, account or network service. Extract a trusted release into a writable folder first.

```powershell
py -3.12 -I -B -X utf8 launch.py serve
```

```sh
python3 -I -B launch.py serve
```

1. Select **EN** if needed. Open **Recompute**. Review the input hash and approve a single run on `observations.csv`. Cancel leaves the study unchanged.
2. Compare the five claims. Six controls average **10**, six treated observations average **12**, and the difference is **2**. The document says **3**. The image label and report both put the treatment mean at **13**. The transcriptions are supplied by the example. No OCR is implied.
3. Follow the citation, source table or evidence graph to inspect original bytes, row numbers and the run. The table copy agrees, while the required `calibration.csv` is missing. Dropping one observation at a time gives a difference from 1.6 to 2.4. This sensitivity range does not provide a confidence interval.
4. Choose **Revise claim**, enter a correction and a reason, then record your judgment. A corrected assertion leaves the source text untouched. Use **Notes** to undo it. A dataset or code change can require a new run.
5. Choose **Export** to save the complete study including comments and original versions. Read `report.html` in a trusted extracted bundle. Verify the original ZIP with an installed copy of Verid. Do not run code from a received bundle.

```sh
python3 -I -B launch.py verify study.zip
python3 -I -B launch.py verify study.zip --replay
```

## Install and recover

- **Windows x64** · Choose a program folder and a separate writable workspace in `Verid-Setup-0.1.18-x64.exe`. Keep the setup file for maintenance. The standalone ZIP also contains `Verid.exe` and the embedded Python runtime. The application is unsigned. Check the published SHA-256 before opening it.
- **Linux** · Extract the Linux archive and run `python3 -I -B packaging/linux/install.py install`. No administrator account is required. Desktop and sign-in entries are optional.
- **Wheel** · In a clean virtual environment run `python -m pip install --no-index --no-deps verid_evidence-0.1.18-py3-none-any.whl`, then `python -I -m verid serve`.
- **Headless** · Append `--no-open` and keep the printed loopback link private. Stop with Ctrl+C. Reopen the same data directory to resume your review. The source launcher's default is `.local/verid` in its working directory. Set `--data-dir` explicitly when moving between folders.
- **Read-only** · Add `--read-only` for an existing database. The viewer may still read and export all records in it.

```sh
python3 -I -B launch.py check
python3 -I -B launch.py backup study-backup.sqlite3
python3 -I -B launch.py restore study-backup.sqlite3 --data-dir restored
python3 -I -B launch.py serve --data-dir restored
```

Only restore a trusted local backup. Existing databases are never replaced. Backups contain every study in that workspace. Evidence exports contain one study and are for inspection and verification.

## Downloads and launchers

[Version 0.1.18](https://github.com/Zeruik/verid/releases/tag/v0.1.18) includes a synthetic `verid-0.1.18-study.zip` for the verification commands above and `benchmark.json` with fixed-case results. Substitute the downloaded archive name for `study.zip`. Compare each download's SHA-256 with the corresponding entry in `SHA256SUMS` obtained from a trusted source. A checksum alone cannot authenticate the publisher.

- `verid-0.1.18-portable.zip` requires 64-bit CPython. Use the `launch.py` commands above.
- `Verid-0.1.18-windows-x64.zip` includes Python. The portable workspace lives in the `data` subfolder next to the executable. Back it up before replacing the folder.
- Extract `verid-0.1.18-linux.tar.gz`. Inside `verid-0.1.18` run `python3 -I -B packaging/linux/install.py verify`, then install as described above. Start with `python3 -I -B "${XDG_DATA_HOME:-$HOME/.local/share}/verid/install.py" serve` and open the printed link on that machine. See [Linux lifecycle and storage](docs/LINUX.md).

## Revision comparison and incremental checks

In **History**, expand an earlier event and select **Compare with current**. Inspect the changed sources, claims, review scope and statistical checks. Exporting that revision includes all originals and notes through that event and leaves the workspace unchanged. Both views use the current rules for recipe compatibility.

These examples assume a fresh workspace after the first demo run. Substitute a study ID and one of its event numbers. Choose a new output filename.

```sh
python3 -I -B launch.py compare --study 1 --at-revision 13
python3 -I -B launch.py export --study 1 --at-revision 13 --include-originals earlier.zip
```

Choose **Check ledger**, then **Check additions** after edits. The second operation rechecks the previous anchor, new events across the workspace and their referenced objects. An older file may have changed without a new event. Run a full check before relying on the workspace. Export always performs a full check.

Use **About Verid → Check for updates** to permit one GitHub request. GitHub sees your connection IP. No files, credentials or study data are sent. Download and verify any new release yourself. Back up first and stop the running instance before upgrading. See [manual updates](docs/UPDATES.md), [changes](CHANGELOG.md), [0.1.18 build instructions](docs/BUILD.md) and [measured performance](docs/PERFORMANCE.md).

Earlier Windows x64 and Ubuntu x86-64 (WSL) checks exercised same-version upgrades. For [9a2d7dc](https://github.com/Zeruik/verid/commit/9a2d7dccc25ef0d9733e040a32c974c5befb4062), a hosted Windows x64 runner tested installation, upgrade from stable 0.1.17 to the 0.1.18 candidate, rollback and workspace retention after uninstall. Ubuntu x64 exercised the browser on virtual X11. Ubuntu ARM64 covered the core and installed entry point. These checks leave physical desktop sessions, Wayland, Windows 10, ARM64 GUI and power loss unverified. [That CI run](https://github.com/Zeruik/verid/actions/runs/53218866351) retained no downloadable packages. Verid binaries are unsigned.

## Limits and review policy

Use only non-sensitive synthetic material or open, licensed sources. The local database is unencrypted. Verid serves its interface on loopback with a private session capability and has no telemetry or remote model integration. Your browser and OS are part of the trust boundary.

CSV, XLSX, PNG, DOCX and PDF are supported in [bounded subsets](docs/FORMATS.md). Each file is limited to 4 MiB. An import is limited to eight files and 8 MiB. The evidence archive is limited to 64 MiB. Preview text is untrusted. Only declared synthetic tables can run the [fixed recipe](docs/ANALYSIS.md). Public sources are retained for inspection. Uploaded code, formulas and macros never run.

The value column must have an explicit measurement unit for comparable claims. Counts are separate. See [units](docs/UNITS.md), [known-answer checks](docs/BENCHMARK.md), [interchange](docs/INTERCHANGE.md) and [verification](docs/VERIFICATION.md). A single-user local verifier cannot detect every fabrication or establish the authority of a signed source.

## Ownership

Original Verid work © 2026 TechABJ · [zeruik@qq.com](mailto:zeruik@qq.com). See [LICENSE](LICENSE), [NOTICE](NOTICE) and [software inventory](SBOM.json). Third-party material retains its own rights and terms.
