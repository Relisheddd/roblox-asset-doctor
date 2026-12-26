---
name: roblox-asset-doctor
description: Diagnose and fix Roblox assets that will not load, play, or show up in Studio or a published game. Use when someone says “my sound won’t play,” “audio is not approved for the requester,” “animation isn’t working,” “asset failed to load,” “it works in Studio but not in game,” or asks about rbxassetid IDs, asset permissions, preload failures, or Rojo asset references.
---

# Roblox Asset Doctor

Help beginners debug sounds, animations, and other Roblox asset references in Rojo projects or scripts pasted into Studio. Follow the evidence; do not assume every failure is an ID typo or an ownership mismatch.

## Workflow

Use plain language and give one step at a time. You cannot see Studio, the Dashboard, or hear audio: the user is your eyes, so tell them exactly where to click and what to paste back.

### 1. Get the evidence

If the project files are here, do section 2 first: a bug visible in the code needs no questions. Then ask only for what is missing. If the user cannot answer, fix what the code proves and put the rest under "You need to do" and "Not verified". Never ask for passwords, cookies, or API keys.

1. **The exact error line.** Studio: Output window. Published game: press F9 (or type `/console` in chat) for the Developer Console.
2. **Where it fails:** Studio playtest, published game, or both? For everyone, or only other players?
3. **What it is:** sound, animation, image, or mesh, and the object's name.
4. **Who owns what:** is the asset on their account, a group, or someone else's? Is the *game* owned by them or a group?
5. **When it was uploaded:** minutes ago, or has it worked before?

### 2. Read the code and scan the IDs

If there are source files, run the scanner, then read each script that touches the asset:

```sh
python3 "${CLAUDE_SKILL_DIR}/scripts/roblox_asset_check.py" path/to/src
```

- `WARN` is a likely typo or placeholder. Confirm it in the code before changing anything.
- Bare number given to an asset property: write `"rbxassetid://<same digits>"`. That is a format fix, not an ID swap. If the digits look made up (`1234567890`), keep them and ask the user to confirm the real ID.
- `CHECK` means the ID is built at runtime or the prefix is added elsewhere. Trace it.
- No findings does **not** mean the asset is fine. The scanner never contacts Roblox and reads only `.lua`/`.luau`. IDs set in Studio or in Rojo `.model.json`, `.project.json`, `.rbxmx` or `.rbxlx` files need a text search or a look at the Properties window.

Search for *every* place that writes the property. A later script may overwrite a correct ID.

**Rojo project:** check that every `$path` in `default.project.json` exists; a missing one can stop the project syncing, so no code fix reaches Studio. Report it, but do not create an empty folder to silence it: with `$path` set, Rojo by default deletes things in that spot it does not know about, which can remove scripts made in Studio.

### 3. Match the symptom, then test that branch

These are starting points, not verdicts. Run the check before stating a cause.

| Symptom | Check first | Section |
|---|---|---|
| "not approved for the requester", "Unauthorized access", or a clickable permission error | Game's permission for that asset, then moderation | 4 |
| Works in Studio, fails in the published game | Still in moderation; game permission; script side; was the latest version published? | 4, 5 |
| Works for the owner, not for others | Moderation; game permission; sound or animation started only on one client | 4, 5, 6 |
| No error, nothing happens | Does the playback line run at all? | 5 |
| Sound object says it is playing, but silence | Volume, distance, or missing wires/listener | 5 |
| Animation plays but looks wrong or is hidden | Priority, another track, rig mismatch | 6 |
| Silent or invisible only the first time | Load timing | 7 |
| Error mentions a malformed or invalid ID | Scanner output, wrong asset type | 2 |

To split code problems from asset problems, swap in a known-good asset of the same type **temporarily**, with the user's agreement (for example a free Creator Store sound). If that works in the same spot, the code is fine: go to section 4. If it also fails, go to section 5 or 6. Put the original ID back afterwards.

### 4. Permission and moderation

Restricted assets need the **game itself** to have permission. Being a collaborator is not enough when a script uses the ID. Animations, audio and video are handled as restricted assets.

1. Creator Dashboard > **Development Items** > pick the asset. Check it exists, is the right type, and is not rejected, archived, or awaiting review. Players cannot see or use an asset in a published game until moderation approves it, so waiting may be the whole fix.
2. Dashboard > the game > **Configurations > Permissions**. Is this asset ID listed?
3. If not, the asset's owner can add it there, or on the asset's **Permissions > Experiences** tab. That tab wants the **universe ID**, not the place ID from the game's web address. This is an easy mix-up.
4. Test again in the published game.

**Before any grant, tell the user it is permanent:** Roblox does not let you revoke a game's permission. Playtesting or pasting an animation ID in Studio can also grant permission automatically if they manage the asset. Let the user do Dashboard actions.

Do not suggest these as fixes:
- "Make it public / Open Use." It is irreversible, and animations cannot be Open Use.
- The **Asset Privacy** toggle. It only sets defaults for *new* images, decals and meshes.
- Re-uploading because the owner differs. A permission grant is the documented route.
- Any way around moderation or copyright. If it was rejected, use something they have rights to.

If they do not own the asset and cannot reach the owner, say so: it cannot be fixed in code. They need a replacement.

### 5. Sound: does it run, load, and reach the player?

Put a temporary probe right before playback:

```lua
print("about to play", sound:GetFullName(), sound.SoundId, "loaded:", sound.IsLoaded, "volume:", sound.Volume)
```

- **Nothing prints:** the script or event never runs. Check script type and location (a `LocalScript` does not run just anywhere, for example not loose in Workspace), errors above it, and names used in `WaitForChild`. One error stops every later line, so a broken animation line can also silence a sound below it.
- **Prints once at join, not on the action:** `Play()` sits at the top of the script. Connect it to the real trigger (for a sword, usually the `Tool`'s `Activated` event). If the code does not show the trigger, ask; if you must assume one, say so in the report.
- **Prints, `loaded: false`:** wait for loading (section 7). Still false means section 4.
- **Prints, loaded, silent:** check `Volume`, any `SoundGroup` volume, and the parent. Inside a part or attachment a `Sound` is 3D and fades with distance; elsewhere it is heard everywhere.
- **`AudioPlayer` instead of `Sound`:** it is silent without wires. 2D needs `AudioPlayer` > `Wire` > `AudioDeviceOutput`. 3D needs `AudioPlayer` > `Wire` > `AudioEmitter`, plus an `AudioListener` > `Wire` > `AudioDeviceOutput`. `SoundService.ListenerLocation` on **Default** only creates a listener in games with voice chat enabled; set it to **Character** or **Camera**.

### 6. Animation: is the track really playing?

```lua
-- LocalScript, player's own character
local player = game:GetService("Players").LocalPlayer
local character = player.Character or player.CharacterAdded:Wait()
local humanoid = character:WaitForChild("Humanoid")
local animator = humanoid:WaitForChild("Animator")
local track = animator:LoadAnimation(animation)
track:Play()
task.wait(0.5)
print("playing:", track.IsPlaying, "length:", track.Length, "priority:", track.Priority)
```

- **`length: 0`:** it has not loaded. Check Output, then section 4.
- **Playing, but no movement:** raise `track.Priority` (for example `Enum.AnimationPriority.Action`), look for another script playing tracks, check for anchored parts, and check the rig matches (R6 animations do not suit R15).
- **Others cannot see it:** play it on that player's client for their own character. For NPCs, load and play it on the server. The `Animator` must be created on the server.
- **"attempt to index nil" near `player.Character`:** the script ran before the character spawned. Wait for it as above.
- **Stops working after respawn:** scripts in `StarterPlayerScripts` run once, but each respawn makes a new character. Load the track again in `player.CharacterAdded`.
- **`Humanoid:LoadAnimation`** is deprecated; use the `Animator` as above.
- **Error on `LoadAnimation`:** the character must be in Workspace first.
- **Stutters or gets worse over time:** load the track once and reuse it. `LoadAnimation` makes a new track every call.

### 7. Loading and other types

- To see a fetch result, use the `PreloadAsync` snippet in `references/diagnosis.md`. `Failure` and `TimedOut` say what happened, not why. Preloading hides first-play delay; it never fixes permission or moderation.
- `MeshPart.MeshId` cannot be changed by a running script. Use `MeshPart:ApplyMesh()` or a prepared copy.
- `rbxgameasset://` names only work in the game they were uploaded to. Copied into another game, they break.

### 8. Fix, verify, report

1. State the likely cause **and the evidence for it**, then make the smallest change. Do not swap IDs, replace assets, or touch unrelated code without asking.
2. Remove temporary prints and test assets.
3. Give a short test: playtest in Studio, publish, join the live game, and have a second player check if others were affected.
4. End with this report:

```
Cause: <confirmed / likely / unknown> - <one sentence>
Evidence: <error line, probe output, or Dashboard status>
Changed: <files and lines, or "nothing">
You need to do: <Dashboard or Studio steps, or "nothing">
Not verified: <anything only a live test can show>
```

If every branch checks out, say the cause is unknown. Suggest searching or posting on the Roblox DevForum with the exact error, and do not guess. Dashboard labels change; `references/sources.md` lists the pages to recheck.
