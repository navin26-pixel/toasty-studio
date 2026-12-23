from pathlib import Path
import re

mp = Path(r"C:\Toasty-Workspace\toasty-studio\backend\main.py")
m = mp.read_text(encoding="utf-8")
original = m

# ---- Fix 1: HTTPException import ----
lines = m.split("\n")
http_fixed = False
for i, line in enumerate(lines[:60]):
    stripped = line.strip()
    if stripped.startswith("from fastapi import"):
        if "HTTPException" in line:
            http_fixed = True
            print(f"HTTPException already imported at line {i+1}")
            break
        if "import (" in line:
            for j in range(i+1, min(i+40, len(lines))):
                if lines[j].strip() == ")":
                    lines.insert(j, "    HTTPException,")
                    http_fixed = True
                    print(f"Added HTTPException to multi-line import at line {j+1}")
                    break
        else:
            lines[i] = line.rstrip() + ", HTTPException"
            http_fixed = True
            print(f"Added HTTPException at line {i+1}")
        break

if not http_fixed:
    lines.insert(0, "from fastapi import HTTPException")
    http_fixed = True
    print("Added standalone HTTPException import at top")

m = "\n".join(lines)

# ---- Fix 2: Move recording routes before SPA catch-all ----
rec_marker = "MAX_RECORDING_BYTES = 500 * 1024 * 1024"
rec_start = m.find(rec_marker)

if rec_start == -1:
    print("ERROR: recording block not found — was the earlier patch applied?")
else:
    prefix = m[:rec_start]
    rec_block = m[rec_start:]

    catch_all_pos = None
    desc = ""

    # @app.get("/{xxx:path}") style
    spa_pat = re.compile(r'@app\.get\(\s*["\']/?\{[^}]+:path\}["\']\s*\)')
    match = spa_pat.search(prefix)
    if match:
        catch_all_pos = match.start()
        desc = f"@app.get with :path at pos {catch_all_pos}"

    # app.mount("/", ...) fallback
    if catch_all_pos is None:
        mount_pat = re.compile(r'app\.mount\(\s*["\']/["\']\s*,')
        match = mount_pat.search(prefix)
        if match:
            catch_all_pos = match.start()
            desc = f"app.mount(/) at pos {catch_all_pos}"

    if catch_all_pos is None:
        print("WARN: no catch-all or mount found — routes may still be shadowed")
    else:
        before = prefix[:catch_all_pos].rstrip()
        after = prefix[catch_all_pos:]
        new_m = before + "\n\n\n" + rec_block.rstrip() + "\n\n\n" + after
        m = new_m
        print(f"Moved recording block before catch-all ({desc})")

if m != original:
    mp.write_text(m, encoding="utf-8")
    print("main.py written with fixes")
else:
    print("main.py unchanged")
