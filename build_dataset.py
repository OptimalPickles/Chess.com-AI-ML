import json
import os
import pandas as pd
from datetime import datetime, timezone
from fetch import load_games, raw_folder, download_or_load, url as api



"""
What data do i need

I need rating difference
I need players/player ratings
Current form
past results against players
winrate with with color

Goal: determine outcome for white

AI assited ideas:
AVg rating(higher avg means more draws)
Avg opponent rating for each player
score differnce(though this could be just used through current form) calculate throuhg game results as game 
    goes on since there is no api data on score throughout the tournament
any missing rating(I can't imagine this happening but i'll look out)
Titles 
"""

draw_results = ["agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"]

out_file = "data/processed/titled_tuesday_dataset.csv"

def pre_tournament_rating(username, start_time, year, month):
    os.makedirs(os.path.join(raw_folder, "players"), exist_ok=True)
    url = api + "/player/" + username + "/games/" + year + "/" + month
    file_path = os.path.join(raw_folder, "players", username + "_" + year + "_" + month + ".json")
    data = download_or_load(url, file_path)
    if data is None:
        return None

    best_game = None
    for game in data["games"]:
        if game["time_class"] != "blitz" or not game["rated"]:
            continue
        if game["end_time"] >= start_time:
            continue 
        if best_game is None or game["end_time"] > best_game["end_time"]:
            best_game = game

    if best_game is None:
        return None

    if best_game["white"]["username"].lower() == username:
        return best_game["white"]["rating"]
    return best_game["black"]["rating"]

def get_result(game):
    white_result = game["white"]["result"]
    if white_result == "win":
        return "white_win"
    if white_result in draw_results:
        return "draw"
    return "black_win"

def downloaded_tournaments():
    tournaments = []
    for tournament_id in os.listdir(raw_folder):
        info_file = os.path.join(raw_folder, tournament_id, "tournament.json")
        if not os.path.exists(info_file):
            continue
        with open(info_file) as f:
            info = json.load(f)
        tournaments.append((info["start_time"], tournament_id))

    tournaments.sort()
    return [tournament_id for start_time, tournament_id in tournaments]

def get_points(label, color):
    if label == "draw":
        return 0.5
    if label == color + "_win":
        return 1
    return 0

def build_rows(tournament_id):

    with open(os.path.join(raw_folder, tournament_id, "tournament.json")) as f:
        start_time = json.load(f)["start_time"]
        start = datetime.fromtimestamp(start_time, tz=timezone.utc)
        year = str(start.year)
        month = "%02d" % start.month

    if start.month == 1:
            prev_year = str(start.year - 1)
            prev_month = "12"
    else:
            prev_year = str(start.year)
            prev_month = "%02d" % (start.month - 1)
    rows = []

    last_rating = {}
    score = {}
    games_played = {}

    games = load_games(tournament_id)
    games.sort(key=lambda game: game["round"])

    for game in games:
        white = game["white"]["username"].lower()
        black = game["black"]["username"].lower()

        if white not in last_rating:
            rating = pre_tournament_rating(white, start_time, year, month)
            if rating is None:
                rating = pre_tournament_rating(white, start_time, prev_year, prev_month)
            last_rating[white] = rating

        if black not in last_rating:
            rating = pre_tournament_rating(black, start_time, year, month)
            if rating is None:
                rating = pre_tournament_rating(black, start_time, prev_year, prev_month)
            last_rating[black] = rating

        label = get_result(game)

        row = {
            "tournament_id": tournament_id,
            "start_time": start_time,
            "round": game["round"],
            "white": white,
            "black": black,
            "white_rating_pre": last_rating.get(white),
            "black_rating_pre": last_rating.get(black),
            "white_score_before": score.get(white, 0),
            "black_score_before": score.get(black, 0),
            "white_games_played": games_played.get(white, 0),
            "black_games_played": games_played.get(black, 0),
            "result": label,
        }
        rows.append(row)

        last_rating[white] = game["white"]["rating"]
        last_rating[black] = game["black"]["rating"]
        score[white] = score.get(white, 0) + get_points(label, "white")
        score[black] = score.get(black, 0) + get_points(label, "black")
        games_played[white] = games_played.get(white, 0) + 1
        games_played[black] = games_played.get(black, 0) + 1

    return rows

def main():
    rows = []
    for tournament_id in downloaded_tournaments():
        tournament_rows = build_rows(tournament_id)
        print(tournament_id, len(tournament_rows), "games")
        rows.extend(tournament_rows)

    if not rows:
        print("No games found in", raw_folder)
        return

    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    df.to_csv(out_file, index=False)

    print("Saved", len(df), "rows to", out_file)
    print(df["result"].value_counts())

if __name__ == "__main__":
    main()
