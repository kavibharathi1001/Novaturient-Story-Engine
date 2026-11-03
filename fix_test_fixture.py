from pathlib import Path
import re

path = Path("tests/test_production_validation_agent.py")
source = path.read_text(encoding="utf-8-sig")

pattern = r'(?m)^(\s*)narration=.*,$'

replacement = '''\\1narration=(
        "Muthu lived in a beautiful Tamil village. Every morning, "
        "he happily walked outside his home and enjoyed the peaceful "
        "surroundings. He listened to birds singing in the trees and "
        "watched the villagers beginning their daily work. As he walked "
        "along the village path, he noticed houses, plants, and trees. "
        "He greeted the people he met and continued with a cheerful smile. "
        "It was a pleasant morning, and a new experience was waiting for him."
    ),'''

updated, count = re.subn(pattern, replacement, source, count=1)

if count != 1:
    raise SystemExit(
        f"Expected to replace one narration line, but matched {count}. "
        "The file was not changed."
    )

backup = Path("tests/test_production_validation_agent.py.before_narration_test_fix")
backup.write_text(source, encoding="utf-8")
path.write_text(updated, encoding="utf-8")

print("SUCCESS: Test narration updated.")
print(f"Backup created: {backup}")
