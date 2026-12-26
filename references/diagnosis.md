# Diagnostic notes and safe checks

## Ask for these details first

- Exact message from Studio **Output** or the client Developer Console (include the asset URI if safe to share).
- Does it fail in edit mode, Studio playtest, or the published client? Does it fail for everyone or only other players/devices?
- What instance/property is used (`Sound.SoundId`, `AudioPlayer.Asset`, `Animation.AnimationId`, image/mesh property)? Is it from the user's account, a group, or the Creator Store?
- Is the experience owned by a user or group, and is it the same experience/universe being granted access? Roblox permissions are per experience, not simply a matching place file; compare the dashboard's experience grant with the ID the creator actually uses.
- Is the asset new/pending, previously working, or recently archived/rejected? Ask the owner to check Creator Dashboard; do not infer status from a generic error alone.

## Diagnostic tree

### A. The script never reaches playback

Add a temporary `print()` before and after the event connection, immediately before playback, and after the call. Check script type/location and runtime side, references/hierarchy, and whether `Play()` is called on the intended instance. A property set in a script may be overwritten elsewhere; search for every write to the ID and playback properties. Remove temporary logs after diagnosis.

### B. `Sound` legacy object

Check `SoundId` contains the correct ID for a sound and `Volume` is nonzero. The official Sound reference defines `IsLoaded` and `Loaded` as load checks; wait for load before first playback if timing is the symptom. Check `IsPlaying` only as playback-state evidence, not proof other clients hear it. If parented to a `BasePart` or `Attachment` in `Workspace`, it is positional: test near the source and inspect rolloff/attenuation and listener position. A Sound not parented to a part/attachment is global at consistent volume per the current Sound reference.

### C. Modular audio objects

The current Creator Docs use `AudioPlayer.Asset` as the asset property; its reference also lists `AssetId` as deprecated in favor of `Asset` (the docs' broader tutorial text may use `AssetID` wording). Check the actual current Studio property and class reference for the installed engine version. Confirm `AudioPlayer:Play()` is reached and the selected topology is connected:

- 2D: `AudioPlayer` → `Wire` → `AudioDeviceOutput`.
- 3D: `AudioPlayer` → `Wire` → `AudioEmitter`, with a listener and a listener-to-output connection; confirm listener location and emitter attenuation. `SoundService.ListenerLocation = Default` creates a listener only in experiences with voice chat enabled, so 3D audio can be silent with everything else correct; set it to `Character` or `Camera`.

Check `AudioPlayer.IsReady` where appropriate. Do not suggest switching legacy Sound to the newer objects unless you also configure the required wiring; changing object type alone is not a permission fix.

### D. Animation

Use the current docs' sequence: character/rig → `Humanoid` or `AnimationController` → `Animator` → `Animation` with `AnimationId` → `Animator:LoadAnimation()` → `AnimationTrack:Play()`. For player characters, Creator Docs show retrieving the existing Animator under the Humanoid. For a non-humanoid rig, add an `AnimationController` and child `Animator`. The Animator reference says the Animator must be in `Workspace` before `LoadAnimation()` and explains client/server replication rules. Check Output and Creator Dashboard permissions independently of track priority. A higher priority only helps when another track masks poses; it does not fix an inaccessible asset or a script that never runs.

### E. Asset access, moderation, and “not approved” messages

Roblox's asset permission system distinguishes restricted assets, asset owner/collaborator access, and experience grants. To use a restricted asset from a script, the **experience itself** needs permission. Inspect the relevant asset's **Permissions → Experiences** and/or the experience's **Configurations → Permissions** view as documented; ensure you are checking the correct universe and asset ID. For a collaborator using an asset in code, the collaborator's access alone does not replace the experience's grant.

Do not tell users to make audio public/open use as the default remedy. Audio and animation have restricted/private workflows; animations cannot be set to Open Use (Roblox announcement, July 2025). The same announcement says playtesting, or pasting the ID in Properties, grants the experience access automatically when the user can share that animation. The asset's Experiences tab takes **universe IDs**, not place IDs. A generic “not approved for requester”/fetch failure does not reliably distinguish missing permission from moderation, a platform bug, or other fetch failure in the evidence reviewed here. Check the asset's dashboard status and exact permissions. **Roblox documents game-level grants for restricted assets as permanent/non-revocable**, so explain that before recommending the user grant an experience access. An asset still in the moderation queue cannot be seen or used by players in a published game until approved. If pending/rejected/archived, changing game code cannot restore that asset; use Roblox's official moderation/account flow or an authorized replacement. Never advise circumventing moderation or copyright.

### F. Preload and fetch status

Use only for relevant instances and first-use delay diagnosis. Example for one `Sound` instance:

```lua
local ContentProvider = game:GetService("ContentProvider")
local sound = workspace:WaitForChild("ImportantSound")

ContentProvider:PreloadAsync({ sound }, function(contentId, status)
    if status ~= Enum.AssetFetchStatus.Success then
        warn("Asset fetch did not succeed:", contentId, status.Name)
    end
end)

if sound.IsLoaded then
    sound:Play()
else
    warn("Sound is not loaded; check Output and the asset's permissions/status")
end
```

The method yields until it processes the requested content and its callback reports each asset's final status. Official API docs say failed assets generate an Output message; the method itself does not error on fetch failure. Therefore a successful `pcall` around it is not proof that every asset loaded. `Failure` and `TimedOut` describe outcomes, not the root cause; inspect permissions, moderation, network/runtime context and test with the target client. The API docs describe `GetAssetFetchStatus()` / its changed signal too. Avoid preloading the whole Workspace or using `RequestQueueSize` as a progress indicator.

## Rojo and Studio context

- A Rojo source file can contain a correctly formatted ID while the corresponding instance is absent, named differently, or overwritten by another script. Trace the Rojo `$path`/instance mapping before changing code.
- For copy/paste workflows, check the script's actual `Script`/`LocalScript` placement in Explorer and test in Play mode, not only editor properties.
- Do not modify `.rbxmx`/`.rbxlx` or remap project instances as a guess. Ask for the relevant project configuration and test after a narrow change.

## Local static checker

Run `python3 "${CLAUDE_SKILL_DIR}/scripts/roblox_asset_check.py" <file-or-folder>` to inventory detectable `rbxassetid://` strings and flag a few literal numeric property assignments, empty IDs, or ID `0`. It skips comments, joins literal pieces such as `"rbxassetid://" .. 123`, and lists runtime-built IDs under `CHECK`. It supports `.lua` and `.luau` only; it does not fully parse Luau, follow variables, examine Studio binary places, query Roblox, determine asset type/access, or test runtime playback. Example code inside strings can produce findings. Treat its output as leads only.
