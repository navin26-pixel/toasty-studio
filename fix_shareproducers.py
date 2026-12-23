from pathlib import Path
import re

mp = Path(r"C:\Toasty-Workspace\toasty-studio\frontend\src\meeting\meeting.ts")
mt = mp.read_text(encoding="utf-8")
orig = mt

lines = mt.split("\n")
start_idx = next((i for i, l in enumerate(lines) if "function shareProducers" in l), None)

if start_idx is None:
    print("meeting.ts: shareProducers NOT FOUND — check file")
else:
    # Find the next top-level function declaration after shareProducers
    end_idx = None
    for i in range(start_idx + 1, len(lines)):
        if re.match(r"^\s*function\s+\w+", lines[i]):
            end_idx = i
            break
    if end_idx is None:
        end_idx = min(start_idx + 20, len(lines))
    removed = end_idx - start_idx
    lines[start_idx:end_idx] = [
        "  function shareProducers(_to?: string) { /* server drives producer state now */ }",
        "",
    ]
    mt = "\n".join(lines)
    mp.write_text(mt, encoding="utf-8")
    print(f"meeting.ts: shareProducers cleaned (removed {removed} lines, replaced with 1-line no-op)")

    # Verify no dangling pieces remain
    remaining = mt.count("if (to) relay")
    print(f"meeting.ts: remaining 'if (to) relay' occurrences: {remaining}")
    print(f"meeting.ts: remaining 'relayAll(m)' occurrences: {mt.count('relayAll(m)')}")
