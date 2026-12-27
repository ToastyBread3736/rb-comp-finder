"""
Build Data_Science_PLAYER_Data_Roles.xlsx from the season CSV plus your own PFF exports.
    python build_workbook.py

  pff/rushing_2014.csv ... pff/rushing_2025.csv   PFF college rushing exports, one per season
  pff/recruiting.csv                              optional: PlayerId, Star Rating (247 composite, e.g. 0.8925)

The season CSV itself is never changed, so no PFF data ends up in it.
"""
import os, re, runpy, sys, tempfile
import openpyxl, pandas as pd

SRC, PFF_DIR, OUT = "Data Science Player Data Base - All Seasons.csv", "pff", "Data_Science_PLAYER_Data_Roles.xlsx"
MAX_CARRY_GAP = 25      # same tolerance role_flags.py uses when it matches a back to the PFF export
# workbook column -> header(s) it can have in the PFF export
COLUMNS = {
    "PFF Rushing Grade": ["grades_run"],
    "PFF Yards After Contact per Att": ["yco_attempt"],
    "PFF Missed Tackles Forced": ["elu_rush_mtf", "avoided_tackles"],
    "PFF Breakaway %": ["breakaway_percent"],
    "PFF Elusive Rating": ["elusive_rating"],
    "PFF Pass Block Grade": ["grades_pass_block"],
    "Targets": ["targets"], "Receptions": ["receptions"], "Receiving Yds": ["rec_yards"],
    "Games Played": ["player_game_count"],
}
REQUIRED = ["player", "position", "team_name", "attempts"]

def read_export(path):
    d = pd.read_csv(path)
    pick = {c: next((h for h in heads if h in d.columns), None) for c, heads in COLUMNS.items()}
    missing = [h for h in REQUIRED if h not in d.columns] + [" or ".join(COLUMNS[c]) for c, h in pick.items() if h is None]
    if missing:
        sys.exit(f"{path} is missing these columns: {', '.join(missing)}\n  It has: {', '.join(map(str, d.columns))}\n"
                 "  Check that this is the college RUSHING export. If PFF renamed a column, rename the header in the file to match.")
    return d, pick

def main():
    if not os.path.exists(SRC): sys.exit(f"Can't find '{SRC}'. Run this from the project folder.")
    data = pd.read_csv(SRC, low_memory=False)
    seasons = sorted(int(m.group(1)) for f in (os.listdir(PFF_DIR) if os.path.isdir(PFF_DIR) else [])
                     if (m := re.fullmatch(r"rushing_(\d{4})\.csv", f)))
    if not seasons: sys.exit("No PFF files found. Put your exports in a folder named pff, named like rushing_2024.csv.")
    exports = {s: read_export(os.path.join(PFF_DIR, f"rushing_{s}.csv")) for s in seasons}     # check them all first

    rec = os.path.join(PFF_DIR, "recruiting.csv")
    if os.path.exists(rec):
        r = pd.read_csv(rec).dropna(subset=["PlayerId", "Star Rating"]).drop_duplicates("PlayerId").set_index("PlayerId")["Star Rating"]
        data["Star Rating"] = data.PlayerId.map(r)

    with tempfile.TemporaryDirectory() as tmp:
        plain = os.path.join(tmp, "plain.xlsx")
        with pd.ExcelWriter(plain, engine="openpyxl") as w:
            for s, g in sorted(data.groupby("Season"), reverse=True): g.to_excel(w, sheet_name=str(int(s)), index=False)
        argv, sys.argv = sys.argv, ["role_flags.py", plain, PFF_DIR, OUT]
        roles = runpy.run_path("role_flags.py")      # adds the role columns and gives us its nickname list
        sys.argv = argv
    norm, alias = roles["norm"], roles["ALIAS"]

    wb = openpyxl.load_workbook(OUT)
    print(f"\n{'season':<8}{'matched':>12}   not matched")
    for s in seasons:
        if str(s) not in wb.sheetnames: print(f"{s:<8}{'':>12}   no backs for this season in the CSV, skipped"); continue
        d, pick = exports[s]
        d = d.assign(k=d.player.map(norm), attempts=pd.to_numeric(d.attempts, errors="coerce").fillna(0))
        ws = wb[str(s)]; col = {c.value: c.column for c in ws[1]}
        missed, total = [], 0
        for r in range(2, ws.max_row + 1):
            name = ws.cell(r, col["Player"]).value
            if not name: continue
            total += 1
            gap = (d[d.k == norm(alias.get(name, name))].attempts - float(ws.cell(r, col["CAR"]).value or 0)).abs()
            if gap.empty or gap.min() > MAX_CARRY_GAP: missed.append(name); continue
            row = d.loc[gap.idxmin()]
            for c, h in pick.items():
                v = pd.to_numeric(row[h], errors="coerce")
                if pd.isna(v): continue
                ws.cell(r, col[c], round(float(v) / 100, 4) if c == "PFF Breakaway %" else float(v))
        print(f"{s:<8}{f'{total - len(missed)}/{total}':>12}   {', '.join(missed[:6])}{' ...' if len(missed) > 6 else ''}")
        if total and len(missed) > total / 4: print("          ^ many misses: is this the right season, with regular season AND postseason included?")
    wb.save(OUT)
    print(f"\nWrote {OUT}")
    absent = [s for s in range(2014, 2026) if s not in seasons]
    if absent: print(f"Seasons with no PFF file (their backs can't be used as comps): {', '.join(map(str, absent))}")

if __name__ == "__main__": main()
