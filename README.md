# roblox-asset-doctor

**Quick install:**

```bash
git clone https://github.com/Relisheddd/roblox-asset-doctor ~/.claude/skills/roblox-asset-doctor
```

A free Claude Code skill for troubleshooting Roblox sounds, animations, and other assets that load, play, or render incorrectly in Studio or a published experience. It guides Claude through the exact error, code path, permission/moderation state, and playback/routing checks instead of guessing that every failure is a bad ID or ownership mismatch.

**For:** beginners vibe coding Roblox games with Claude Code, whether they use Rojo or paste scripts into Studio.

**Research snapshot:** 2026-12-25. Roblox permissions, Creator Dashboard labels, and engine APIs change; see [sources and uncertainty notes](references/sources.md).

## What it helps with

- “my sound won’t play” / “audio is not approved for the requester”
- “animation isn’t working” / “it works in Studio but not in game”
- Asset URI/property mistakes, restricted asset permissions, and confusing fetch failures
- Legacy `Sound` playback versus the newer modular audio graph (`AudioPlayer`, `Wire`, emitter/listener/output)
- `ContentProvider:PreloadAsync()` callback statuses and first-use loading checks
- A read-only Python static scanner for detectable asset ID references in `.lua`/`.luau` files

The skill explicitly distinguishes the Asset Privacy **setting** (creation defaults for Images, Decals, Meshes) from Roblox's broader restricted asset permission system used by audio/video/animations. It does not assume account/group ownership equality is the current animation-permissions rule.

## Install in Claude Code

Personal install (available across your Claude Code projects on this machine):

```sh
mkdir -p ~/.claude/skills
cp -R path/to/roblox-asset-doctor ~/.claude/skills/
```

Project-only install (from a repository root):

```sh
mkdir -p .claude/skills
cp -R path/to/roblox-asset-doctor .claude/skills/
```

Replace `path/to` with the location of your downloaded copy. Invoke it as `/roblox-asset-doctor` or describe a matching problem; Claude Code may also select it based on the skill description.

## Example prompts

- “My uploaded sound works in Studio but not in the published game. Here’s the exact Output error. Check the sound script and help me tell if it’s code, permissions, or moderation.”
- “My animation script runs without an error but the character stays still. Trace the Animator and ID in this Rojo project, then suggest the smallest fix.”
- “This AudioPlayer is silent. Check the current objects and wires and show me how to test the 2D output path.”
- “Scan `src/` for asset IDs and tell me which ones need manual verification. Don’t change any IDs.”
- “I’m getting `AssetFetchStatus.Failure`. Explain what this status does and does not prove, then give me a client-side test plan.”

## Static checker

Run it with Python 3 and no third-party packages:

```sh
python3 scripts/roblox_asset_check.py src
python3 scripts/roblox_asset_check.py src --json
python3 scripts/roblox_asset_check.py src --fail-on-warning
```

It lists literal asset IDs with their guessed type. `WARN` marks likely mistakes: empty or zero IDs, mistyped URIs, web page links, and bare numbers given to an asset property. `CHECK` marks things to trace by hand, such as IDs built at runtime. Exit code is 0 normally, 1 for warnings with `--fail-on-warning`, and 2 if a path is missing or unreadable. It does not inspect `.rbxl` binary place files, `.rbxlx`/`.rbxmx` XML, Studio properties, the final value of runtime-built IDs, web permissions, moderation status, or runtime playback. Hidden folders such as `.claude` are skipped. Comments are skipped; example code inside strings may still be reported. A clean run does not prove an asset is accessible or valid.

## Tests

From this folder:

```sh
python3 -m unittest discover -s tests -v
```

The 22 tests cover comments, long strings, concatenation, string interpolation, mistyped URIs, bare numbers, config tables, folder skipping, and CLI output and exit codes. They test only the scanner. This does not replace testing the skill against a live Roblox project or using Studio/Player.

## Limitations

- The skill cannot infer access rights or moderation state from an asset ID or static source. The user must inspect the Creator Dashboard and run the experience in Studio/client.
- A “not approved”/fetch failure message is not treated as a unique cause; the sources reviewed do not map each enum/error to one root cause.
- It does not upload, re-upload, publish, make assets public, grant/revoke permissions, or bypass moderation. Account/dashboard actions require the user's explicit involvement.
- Forum posts reflect individual reports, not proof of prevalence, platform-wide incidents, or the responder's diagnosis.
- References point to the live Creator Docs `main` branch as read on 2026-12-25, not a pinned or archived version.

## Sources

See [references/sources.md](references/sources.md) for Roblox Creator Docs raw source files, official DevForum announcements, recent users' wording, dates, conflicts, and items the sources do not establish. See [references/diagnosis.md](references/diagnosis.md) for the practical checklist and sample fetch diagnostic.

## License

MIT. See [LICENSE](LICENSE).

## License

MIT. See [LICENSE](LICENSE).
