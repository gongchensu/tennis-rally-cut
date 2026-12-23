# Tennis Rally Cut

A Codex skill for cutting local tennis footage into playable points. It exports an MP4 with original audio and one chapter per point, plus a CSV mapping the edit to the source. It works best with fixed baseline footage in 16:9 with audio.

[中文文档](README.md)

Version 1.2.0 adds full-court motion sheets for every cut. Review the last stroke, the last visible live ball and its outcome, including each serve before a retry. Follow tape deflections to the bounce or net drop. Keep the receiver’s reaction when the line call is unclear. Existing cut lists work. Earlier reviews require additional evidence.

## Complete points in highlights (v1.5.0)

Match and player highlights start before the serve and show the result unless the user explicitly requests an excerpt. Use `render --highlights FULL_CSV STARTS_DIR` to check every selected segment against the full point list and reviewed serves. For custom edits, run `starts --check --full-cuts FULL_CSV` on the actual selection before assembly. Missing retries, shortened segments and unverified starts block highlight export. See SKILL.md for the workflow.

## Preview limits and checkpoints in v1.4.0

Keep full review sheets and audio local. Before sending any preview, run `python3 tennis-rally-cut/scripts/preview_budget.py --work work reserve work/crop.jpg`. Send only on exit code 0. Both skills share a local ledger in the same work directory. The default estimates switch to smaller batches at 30 MiB and stop media at 45 MiB. These are precautions. Actual request limits vary. Without readable session history, the helper uses a smaller allowance. Save review tables with `checkpoint.py save` and verify the snapshot with `checkpoint.py verify` before resuming unresolved points. See the [workflow](tennis-rally-cut/references/previews.md).

## Install

1. Download the ZIP from the **Assets** section of the [latest release](https://github.com/gongchensu/tennis-rally-cut/releases/latest).
2. Extract it and run `python3 install.py` on macOS or Linux, or `py -3.12 install.py` on Windows. Use 64-bit Python 3.12. The installer needs network access to download dependencies and runs a self-check.
3. Once you see `PASS`, open a new Codex conversation. Restart Codex if the skill does not appear. The default install location is `.agents/skills/tennis-rally-cut` in your home directory.

You can also give a local Codex session the release link and ask it to read the installation instructions, run the installer, and verify the self-check.

## Use

> Use $tennis-rally-cut on this local tennis video. Keep complete points with the original audio, keep first and second serves in the same chapter, and remove dead time and points interrupted by stream freezes. Review the final ball of each point and export an MP4 and a timing CSV.

Candidate detection should be checked against the footage. Try a short sample when changing camera angle. Installation and sample export have been tested on Apple silicon macOS. Windows and Linux have install commands and are untested on real machines.

Download a newer release and add `--upgrade` to the installation command to replace an installed copy with a backup. For a [bug report](https://github.com/gongchensu/tennis-rally-cut/issues), include the skill version, OS, camera angle, and edit time for the affected point.

## Score overlay in v1.3.0

Create a verified scores.json with tennis-match-analysis v1.1.0 or later. Use the installed launcher with `render source.mp4 cuts.csv scored.mp4 --scoreboard scores.json`. Match point IDs exactly. All clips of one point share the pre-serve score. Set `--score-font` for local fonts and `--score-preview` for provisional data. Only use `--score-tail 0.5` if every set ends with at least half a second of dead time. Reuse the cache and choose a fresh output path after corrections.
