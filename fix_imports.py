from pathlib import Path

sigp = Path(r"C:\Toasty-Workspace\toasty-studio\backend\signaling.py")
sig = sigp.read_text(encoding="utf-8")

# Find the "from . import ..." line and add prodchat + producer + host if not present
lines = sig.split("\n")
fixed = False
for i, line in enumerate(lines):
    if line.startswith("from . import"):
        # make sure all three modules are imported
        needed = ["host", "moxie_channel", "prodchat", "producer", "store", "config"]
        # parse existing names
        existing = set()
        if "(" in line:
            # multi-line import
            block_end = i
            for j in range(i, min(i+20, len(lines))):
                if ")" in lines[j]:
                    block_end = j
                    break
            block = "\n".join(lines[i:block_end+1])
            for n in needed:
                if f" {n}," not in block and f" {n} " not in block and f"({n}," not in block:
                    # insert before closing paren
                    lines.insert(block_end, f"    {n},")
                    fixed = True
            break
        else:
            # single line: from . import config, host, store
            names = line.split("import", 1)[1].strip().split(",")
            names = [n.strip() for n in names if n.strip()]
            for n in needed:
                if n not in names:
                    names.append(n)
            lines[i] = "from . import " + ", ".join(sorted(set(names)))
            fixed = True
            break

if fixed:
    sigp.write_text("\n".join(lines), encoding="utf-8")
    print("signaling.py: prodchat+producer imports fixed")
else:
    print("signaling.py: no `from . import` line found — check manually")

# Verify
sig = sigp.read_text(encoding="utf-8")
has_prodchat = "prodchat" in sig.split("\n")[8] or any("prodchat" in l and l.startswith("from . import") for l in sig.split("\n")[:20])
has_producer = "producer" in sig.split("\n")[8] or any("producer" in l and l.startswith("from . import") for l in sig.split("\n")[:20])
print(f"  prodchat imported: {has_prodchat}")
print(f"  producer imported: {has_producer}")
