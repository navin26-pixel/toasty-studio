from pathlib import Path

S = Path(r"C:\Toasty-Workspace\toasty-studio")

# --- index.html ---
hp = S / "frontend" / "index.html"
h = hp.read_text(encoding="utf-8")
orig = h

# 1) Add #history inside #home
if 'id="history"' not in h:
    marker = '<p id="homeError" class="error" role="alert"></p>'
    if h.count(marker) == 1:
        add = (
            marker
            + '\n    <section id="history" hidden>\n'
            + '      <h2>Your sessions</h2>\n'
            + '      <ul id="historyList"></ul>\n'
            + '    </section>'
        )
        h = h.replace(marker, add, 1)
        print("index.html: #history section added")
    else:
        print(f"index.html WARN: home marker count = {h.count(marker)}")

# 2) Add #endedRecordings inside #ended
if 'id="endedRecordings"' not in h:
    marker = '<p id="endedText" class="muted"></p>'
    if h.count(marker) == 1:
        h = h.replace(
            marker,
            marker + '\n    <div id="endedRecordings"></div>',
            1,
        )
        print("index.html: #endedRecordings added")
    else:
        print(f"index.html WARN: ended marker count = {h.count(marker)}")

# 3) Add CSS before </head>
if '.history-list' not in h:
    css = (
        '  <style>\n'
        '    #history { margin-top: 28px; text-align: left; min-width: 320px; max-width: 500px; }\n'
        '    #history h2 { font-size: 13px; letter-spacing: 0.6px; text-transform: uppercase; color: #888; margin: 0 0 10px 0; }\n'
        '    .history-list { list-style: none; padding: 0; margin: 0; }\n'
        '    .history-item { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 8px; background: rgba(255,255,255,0.04); margin-bottom: 6px; }\n'
        '    .history-meta { display: flex; flex-direction: column; min-width: 0; text-align: left; }\n'
        '    .history-title { font-size: 13px; color: inherit; }\n'
        '    .history-sub { font-size: 12px; color: #888; }\n'
        '    .history-download { flex-shrink: 0; }\n'
        '    #endedRecordings { margin: 12px 0; text-align: left; }\n'
        '    #endedRecordings .history-list { text-align: left; }\n'
        '  </style>\n'
        '</head>'
    )
    if '</head>' in h:
        h = h.replace('</head>', css, 1)
        print("index.html: history CSS added")
    else:
        print("index.html WARN: </head> not found")

if h != orig:
    hp.write_text(h, encoding="utf-8")

# --- main.ts ---
mp = S / "frontend" / "src" / "main.ts"
if not mp.exists():
    print(f"main.ts MISSING at {mp}")
else:
    m = mp.read_text(encoding="utf-8")
    if "history/history-ui" not in m:
        m = 'import "./history/history-ui";\n' + m
        mp.write_text(m, encoding="utf-8")
        print("main.ts: import added at top")
    else:
        print("main.ts: history import already present")
