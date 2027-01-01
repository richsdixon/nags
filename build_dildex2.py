"""Build dildex2.parquet from the historical parquet and one daily racecard."""

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd


HIST_COLUMNS = [
    "Id", "Course", "RaceDate", "RaceTime", "Race", "Type", "Class",
    "AgeLimit", "Prize", "Ran", "Distance", "Going", "FPos", "TotalBtn",
    "CardNo", "HorseName", "Draw", "Sp", "Age", "WeightLBS", "Favs",
    "Aid", "Trainer", "Jockey", "Allow", "OR",
]
EXPORT_COLUMNS = [
    "RaceID", "Course", "RaceDate", "Time", "Race", "Type", "Class",
    "AgeLimit", "Prize", "Run", "Dist", "Going", "FPos", "TotalBtn",
    "No", "Horse", "Draw", "Odds", "Age", "Weight", "Favs", "Aid",
    "Trainer", "Jockey", "Allow", "OR", "Days", "Race Type + Handicap",
    "Race Group", "PRB", "Places", "DistGroup",
]
RACE_GROUPS = {
    "Flat Handicap": "Fh", "Flat Non-Handicap": "Fnh",
    "Hurdle Handicap": "Hh", "Hurdle Non-Handicap": "Hnh",
    "Chase Handicap": "Ch", "Chase Non-Handicap": "Cnh",
    "National Hunt Flat": "NF",
}
RACE_EXCEPTIONS = {
    '"Peterborough Chase Day" Sunday 5th December Novices\' Hurdle (GBB Race)': "Hnh",
    "Bobbyjo Chase Day February 21st Mares Maiden Hurdle": "Hnh",
    "Book For Bobbyjo Chase Day 26th February Mares Maiden Hurdle (Div 1)": "Hnh",
    "Book For Bobbyjo Chase Day 26th February Mares Maiden Hurdle (Div 2)": "Hnh",
    "Building Innovation Tapered Chase Mares Novices Hurdle": "Hnh",
    "Chasetown Civil Engineering Mares' Handicap Hurdle": "Hh",
    "Eyes Down For The Cranmers Chase Handicap Hurdle": "Hh",
    "Fairyhouse Bobbyjo Chase Day 27th February Mares Maiden Hurdle (Div 1)": "Hnh",
    "Fairyhouse Bobbyjo Chase Day 27th February Mares Maiden Hurdle (Div 2)": "Hnh",
    "Order New Timeform Chasers And Hurdlers Handicap Chase": "Ch",
    'Tay Valley Chasers Patrick Crofts Memorial Junior "National Hunt" Hurdle (GBB Race)': "Hnh",
    "William Hill Stayers Hurdle Top Price Guarantee Handicap Chase": "Ch",
    "Williamhill Champion Chase Top Price Guarantee Maiden Hurdle (GBB Race)": "Hnh",
    "Williamhill Stayers Hurdle Top Price Guarantee Handicap Chase": "Ch",
}
DIST_GROUPS = dict(zip(
    ["4f", "5f", "6f", "7f", "1m", "1m 1f", "1m 2f", "1m 3f", "1m 4f",
     "1m 5f", "1m 6f", "1m 7f", "2m", "2m 1f", "2m 2f", "2m 3f",
     "2m 4f", "2m 5f", "2m 6f", "2m 7f"],
    ["Sprint"] * 3 + ["7f"] + ["Mile"] * 2 + ["Middle"] * 3
    + ["Long"] * 3 + ["Long2m"] * 4 + ["Long2m3"] * 4,
))
NON_FINISH_CODES = {"PU", "F", "U", "B", "RR", "RO", "S", "R", "C", "P", "D", "-", "DQ"}
NAN_STRING_COLUMNS = [
    "Course", "Race", "Class", "AgeLimit", "Dist", "Going", "No",
    "Horse", "Odds", "Age", "Weight", "Favs", "Aid", "Trainer", "Jockey", "Days",
]


def find_inputs():
    root = Path.home() / "Dropbox" / "Horses"
    history = root / "Hist" / "hist.parquet"
    if not history.is_file():
        raise FileNotFoundError(f"Missing historical data: {history}")
    return root


def clean_integer(series):
    text = (
        series.astype("string")
        .str.replace(",", "", regex=False)
        .str.replace("\u00a3", "", regex=False)
        .str.strip()
        .replace("", pd.NA)
    )
    return pd.to_numeric(text, errors="coerce").astype("Int64")


def build(root, daily_csv):
    history = pd.read_parquet(root / "Hist" / "hist.parquet", columns=HIST_COLUMNS)
    today_date = pd.to_datetime(daily_csv.name[:6], format="%y%m%d")
    today = pd.read_csv(daily_csv, encoding="cp1252", dtype="string", low_memory=False)

    history = history.rename(columns={
        "Id": "RaceID", "Ran": "Run", "HorseName": "Horse",
        "Distance": "Dist", "RaceTime": "Time", "Sp": "Odds",
        "WeightLBS": "Weight", "CardNo": "No",
    })
    today = today.drop(columns=["CDB", "BR2", "BR3", "BRY", "Weight", "Id"], errors="ignore")
    today = today.rename(columns={"RaceDesc": "Race", "Value": "Prize", "WtLbs": "Weight"})
    today["RaceDate"] = today_date

    fractional = today["Odds"].astype("string").str.contains("/", na=False)
    odds_parts = today.loc[fractional, "Odds"].astype("string").str.split("/", n=1, expand=True)
    today.loc[fractional, "Odds"] = (
        pd.to_numeric(odds_parts[0], errors="coerce")
        / pd.to_numeric(odds_parts[1], errors="coerce")
    ).astype("string")

    for data in (history, today):
        data["Dist"] = data["Dist"].astype("string").str.replace(r"\s*\d+y\s*$", "", regex=True).str.strip()
    history["RaceDate"] = pd.to_datetime(history["RaceDate"], format="%d-%b-%y", errors="coerce")
    today["RaceDate"] = pd.to_datetime(today["RaceDate"], errors="coerce")
    history["Type"] = "Hist"
    today["Type"] = "Today"
    today = today.loc[:, ~today.columns.duplicated()].copy()
    data = pd.concat([history, today], ignore_index=True, sort=False)
    data["Going"] = data["Going"].astype("string").str.replace(r"\s*\(.*$", "", regex=True).str.strip()
    for column in ("RaceID", "Id", "Prize", "Draw", "Allow", "OR"):
        if column in data.columns:
            data[column] = clean_integer(data[column])

    data["Run"] = data.groupby("RaceID", dropna=False)["RaceID"].transform("size")
    race = data["Race"]
    handicap = race.str.contains("Handicap").astype(int)
    hurdle = race.str.contains("Hurdle").astype(int)
    chase = race.str.contains("Chase").astype(int)
    race_type = (
        np.where(hurdle == 1, "Hurdle", "") + " "
        + np.where(chase == 1, "Chase", "") + " "
        + np.where(handicap == 1, "Handicap", "")
    )
    race_type = pd.Series(race_type, index=data.index).replace({
        "  Handicap": "Flat Handicap", "  ": "Flat Non-Handicap",
        "Hurdle  ": "Hurdle Non-Handicap", "Hurdle  Handicap": "Hurdle Handicap",
        " Chase ": "Chase Non-Handicap", " Chase Handicap": "Chase Handicap",
    })
    data["Race Type + Handicap"] = race_type
    data["Race Group"] = race_type.map(RACE_GROUPS).fillna(race.map(RACE_EXCEPTIONS))
    data["DistGroup"] = data["Dist"].map(DIST_GROUPS)

    run = data["Run"]
    data["Places"] = np.select(
        [run.between(5, 7), run.between(8, 15), run.ge(16) & handicap.eq(1), run.ge(16)],
        [2, 3, 4, 3],
        default=1,
    )
    if run.gt(100).any():
        raise ValueError("The original Places table supports at most 100 runners")

    time_parts = data["Time"].astype("string").str.strip().str.extract(r"^(?P<hour>\d{1,2}):(?P<minute>\d{2})")
    hour = pd.to_numeric(time_parts["hour"], errors="coerce")
    minute = pd.to_numeric(time_parts["minute"], errors="coerce")
    hour_24 = hour.where(~hour.between(1, 9).fillna(False), hour + 12)
    time = hour_24.astype("Int64").astype("string").str.zfill(2) + minute.astype("Int64").astype("string").str.zfill(2)
    data["Time"] = time.where(hour.notna() & minute.notna(), pd.NA)

    non_finish = data["FPos"].astype("string").str.strip().str.upper().isin(NON_FINISH_CODES)
    data["FPos"] = data["FPos"].astype("object")
    data.loc[non_finish, "FPos"] = data.loc[non_finish, "Run"]
    position = pd.to_numeric(data["FPos"], errors="coerce")
    data["PRB"] = np.where(run.gt(1) & position.notna(), (run - position) / (run - 1), pd.NA)
    data["FPos"] = data["FPos"].astype("string")

    result = data.loc[:, EXPORT_COLUMNS].copy()
    for column in NAN_STRING_COLUMNS:
        result[column] = result[column].astype(pd.StringDtype(na_value=np.nan))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the default output file")
    parser.add_argument("--card", type=Path, help="Override today's racecard CSV")
    args = parser.parse_args()
    root = find_inputs()
    card_date = datetime.now(ZoneInfo("Europe/London")).strftime("%y%m%d")
    daily_csv = args.card or Path.home() / "git" / "nags" / "cards" / f"{card_date}racecard.csv"
    if not daily_csv.is_file():
        raise FileNotFoundError(f"Missing racecard: {daily_csv}")
    output = args.output or root / "Dildex2" / "dildex2.parquet"
    result = build(root, daily_csv)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp.parquet")
    result.to_parquet(temporary, index=False)
    temporary.replace(output)
    print(f"Saved {len(result):,} rows and {len(result.columns)} columns to {output}")


if __name__ == "__main__":
    main()
