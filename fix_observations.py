from pathlib import Path
import re

wp = Path(r"C:\Toasty-Workspace\toasty-studio\frontend\src\producer\workspace.ts")
ws = wp.read_text(encoding="utf-8")

if "addObservation(obs:" in ws:
    print("workspace.ts: addObservation already present, checking setObservations")
else:
    # Find "destroy() {" line inside the return block — insert before it
    # Use regex tolerant of whitespace. Match the last occurrence of destroy() in the file.
    matches = list(re.finditer(r'(?m)^(\s*)destroy\s*\(\s*\)\s*\{', ws))
    if not matches:
        print("workspace.ts ERROR: destroy() method not found")
    else:
        # Take the LAST destroy() (should be the one inside the returned object)
        m = matches[-1]
        indent = m.group(1)
        insert_pos = m.start()
        methods = (
            f"{indent}addObservation(obs: Observation) {{\n"
            f"{indent}  obsEmpty.remove();\n"
            f"{indent}  obsList.append(renderObservation(obs));\n"
            f"{indent}  obsList.scrollTop = obsList.scrollHeight;\n"
            f"{indent}}},\n"
            f"{indent}setObservations(list: Observation[]) {{\n"
            f"{indent}  obsList.replaceChildren();\n"
            f"{indent}  if (!list.length) obsList.append(obsEmpty);\n"
            f"{indent}  for (const obs of list) obsList.append(renderObservation(obs));\n"
            f"{indent}}},\n"
        )
        ws = ws[:insert_pos] + methods + ws[insert_pos:]
        wp.write_text(ws, encoding="utf-8")
        print(f"workspace.ts: addObservation/setObservations inserted at line {ws[:insert_pos].count(chr(10)) + 1}")

# Verify
ws = wp.read_text(encoding="utf-8")
print(f"  addObservation in file: {'addObservation(obs:' in ws}")
print(f"  setObservations in file: {'setObservations(list:' in ws}")
