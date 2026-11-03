# Kadhai Koodu Story Factory — Duration Fix

## What this patch changes
- Raises screenplay completion budget from 3,400 to 6,000 tokens.
- Makes the screenplay prompt explicitly require narration long enough for each declared scene duration.
- Adds a deterministic screenplay validation error when narration word count is too low for a 15+ second scene. This feeds into the existing screenplay validation/retry path.
- Checks synthesized narration WAV durations before FFmpeg assembly.
- Rejects an 8-minute production as successful if the final MP4 is materially shorter than the declared screenplay duration.
- Keeps short integration fixtures (such as the two 4-second scene test) exempt from the full-length gate.

## Apply
1. Extract this ZIP.
2. Open PowerShell in `C:\kavibharathi\kadhai-koodu-story-factory`.
3. Activate your `.venv` if it is not already active.
4. Run:

```powershell
python "C:\path\to\extracted\kadhai_koodu_duration_fix\apply_duration_fix.py"
```

Replace the path with the actual extracted script path.

The script validates every expected source-code anchor before writing. It creates timestamped backups in `.duration_fix_backups`.

## Verify

```powershell
python -m compileall app
pytest -q
pytest -v -s -m media tests\test_story_video_e2e.py
```

Then rerun:

```powershell
python scripts\produce_story_video.py `
    --text-file data\stories\kind_grandmother.txt `
    --title "அன்பான பாட்டி" `
    --source-type original `
    --rights-confirmed
```

## Important
This patch improves screenplay length and adds guards; it does not guarantee that a model always generates a valid 8-minute script on the first try. If the existing retry budget or Groq quota prevents a good regeneration, the pipeline will fail clearly rather than silently accepting an under-length MP4. Do not publish a failed/short output as an 8-minute episode.
