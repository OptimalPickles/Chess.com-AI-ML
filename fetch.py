import json
import os
import sys
import time
import requests

#I can calculate the points during the game tornament by looking at each game result not sure if it is useful though

url = "https://api.chess.com/pub"
raw_folder = "data/raw"
header = {"User-Agent": "titled-tuesday-outcome-model Chess.com username: VinnyElBadazz"}


def download(url):
    for attempt in range(3):
        response = requests.get(url, headers=header)
        time.sleep(0.25)

        if response.status_code == 200:
            return response.json()

        if response.status_code == 429 or response.status_code >= 500:
            time.sleep(2)
        else:
            return None
        
def download_or_load(url, file_path):
    if os.path.exists(file_path):
        with open(file_path) as f:
            return json.load(f)

    data = download(url)
    if data is not None:
        with open(file_path, "w") as f:
            json.dump(data, f)
    return data

def fetch_tournament(tournament_id):
    folder = os.path.join(raw_folder, tournament_id)
    os.makedirs(folder, exist_ok=True)

    tournament = download_or_load(url + "/tournament/" + tournament_id, os.path.join(folder, "tournament.json"))
    if tournament is None or tournament["status"] != "finished":
        return 0

    game_count = 0

    for round_url in tournament["rounds"]:
        round_number = int(round_url.split("/")[-1])
        games_url = round_url + "/1"
        games_file = os.path.join(folder, "round_%02d.json" % round_number)

        games_data = download_or_load(games_url, games_file)
        if games_data is None:
            print("  could not download round", round_number)
            continue

        game_count += len(games_data["games"])

    return game_count

def find_titled_tuesdays(players, months, year):
    found = set()

    for player in players:
        data = download(url + "/player/" + player + "/tournaments")
        if data is None:
            continue

        for t in data["finished"]:
            tournament_id = t["@id"].split("/")[-1]
            parts = tournament_id.split("-")
            if not tournament_id.startswith("titled-tuesday-blitz-") or len(parts) != 7:
                continue

            month = parts[3]
            day = parts[4]
            event_year = parts[5]
            if month in months and event_year == year:
                found.add(tournament_id)

    return sorted(found)

def load_games(tournament_id):
    folder = os.path.join(raw_folder, tournament_id)
    games = []

    for file_name in sorted(os.listdir(folder)):
        if not file_name.startswith("round_"):
            continue

        round_number = int(file_name.replace("round_", "").replace(".json", ""))
        with open(os.path.join(folder, file_name)) as f:
            games_data = json.load(f)

        for game in games_data["games"]:
            game["round"] = round_number
            game["tournament_id"] = tournament_id
            games.append(game)

    return games
def main():
    profile_name = "quick"
    if len(sys.argv) > 1:
        profile_name = sys.argv[1]

    with open("config.json") as f:
        profile = json.load(f)["profiles"][profile_name]

    if "tournament_ids" in profile:
        tournament_ids = profile["tournament_ids"]
    else:
        tournament_ids = find_titled_tuesdays(profile["seed_players"], profile["months"], profile["year"])

    print("Profile:", profile_name, "-", len(tournament_ids), "tournaments")

    total = 0
    for tournament_id in tournament_ids:
        print(tournament_id)
        count = fetch_tournament(tournament_id)
        print(" ", count, "games")
        total += count

    print("Done:", total, "games saved in", raw_folder)

if __name__ == "__main__":
    main()
