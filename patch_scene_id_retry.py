from pathlib import Path
from datetime import datetime
import ast
import os
import shutil
import tempfile

target = Path("app/agents/screenplay_agent.py")
src = target.read_text(encoding="utf-8-sig")

old = '''                returned_ids = [item.scene_id for item in result.repairs]
                if len(returned_ids) != len(set(returned_ids)) or set(returned_ids) != pending_ids:
                    raise ValueError(
                        "Narration repair returned missing, duplicate, or unexpected scene IDs; screenplay was not changed."
                    )

                for item in result.repairs:
'''

new = '''                returned_ids = [item.scene_id for item in result.repairs]
                duplicate_ids = {
                    scene_id
                    for scene_id in returned_ids
                    if returned_ids.count(scene_id) > 1
                }
                unexpected_ids = set(returned_ids) - pending_ids

                # Reject ambiguous responses, but use the remaining repair
                # attempts to recover instead of aborting the whole pipeline.
                if duplicate_ids or unexpected_ids:
                    feedback = (
                        "Your previous response contained invalid scene IDs. "
                        f"Duplicate IDs: {sorted(duplicate_ids)}. "
                        f"Unexpected IDs: {sorted(unexpected_ids)}. "
                        "Return exactly one repair for each requested scene ID."
                    )
                    continue

                # A partial response is allowed. Any omitted scenes retain
                # their previous narration and will be requested again because
                # their word counts remain below the required minimum.
                for item in result.repairs:
'''

if src.count(old) != 1:
    raise SystemExit(
        "Expected code block was not found exactly once. No changes made."
    )

updated = src.replace(old, new, 1)

# Parse and compile before changing the source file.
ast.parse(updated)
compile(updated, str(target), "exec")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = target.with_name(
    f"{target.name}.before_scene_id_retry_{stamp}"
)
shutil.copy2(target, backup)

fd, temp_name = tempfile.mkstemp(
    prefix=target.name + ".",
    suffix=".tmp",
    dir=str(target.parent),
)

try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(updated)
        handle.flush()
        os.fsync(handle.fileno())

    temp_path = Path(temp_name)
    check = temp_path.read_text(encoding="utf-8")
    ast.parse(check)
    compile(check, str(target), "exec")

    os.replace(temp_path, target)

except Exception:
    try:
        os.unlink(temp_name)
    except OSError:
        pass
    raise

print("Patch applied successfully.")
print(f"Backup: {backup}")
print(f"Updated file size: {target.stat().st_size} bytes")
