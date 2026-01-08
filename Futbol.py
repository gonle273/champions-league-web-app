import requests
import pyodbc
import datetime

# --- Configuration ---
DB_SERVER = r"LAPTOP-37LVJOV9"
DB_DATABASE = "ChampionsLeague"
API_MATCHES_TOKEN = "8ee6176fc1bb422b8100025104620e9d"
API_MATCHES_URL = "https://api.football-data.org/v4/competitions/CL/matches"
API_SCORER_TOKEN = "2b5b28b0acmshe1d6b5cb319a962p128161jsnb39283620f0a"
API_SCORER_URL = "https://v3.football.api-sports.io/players/topscorers?league=2&season=2024" #đợi hết mùa mới cập nhật được
API_SPORTS_LEAGUE_ID = 2
API_SPORTS_SEASON_YEAR = datetime.datetime.now().year
if datetime.datetime.now().month < 7:
    API_SPORTS_SEASON_YEAR -= 1
# ----------------------

# Connect to SQL Server via ODBC
try:
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={DB_SERVER};"
        f"DATABASE={DB_DATABASE};"
        f"Trusted_Connection=yes;"
    )
    conn = pyodbc.connect(conn_str)
    cursor = conn.cursor()
    print("Database connection successful.")
except Exception as e:
    print(f"Database connection error: {e}")
    exit()

headers = {
    "Accept": "application/json",
    "X-Auth-Token": API_MATCHES_TOKEN
}

payload={}
header2 = {
    'x-rapidapi-key': API_SCORER_TOKEN,
    'x-rapidapi-host': 'v3.football.api-sports.io'
}

scorers_params = {
    'league': API_SPORTS_LEAGUE_ID,
    'season': API_SPORTS_SEASON_YEAR # Use the calculated year
}

# --- Function to get or insert team ---
def get_or_insert_team(team_id, team_name, crest_url):
    if not team_id or not team_name:
        return False

    crest_url = crest_url if crest_url else ''

    try:
        cursor.execute("SELECT TeamID, TeamName, Crest FROM Teams WHERE TeamID = ?", (team_id,))
        team_row = cursor.fetchone()

        if team_row:
            db_team_id, db_team_name, db_crest = team_row
            db_crest = db_crest if db_crest else ''

            needs_update = False
            if team_name != db_team_name:
                needs_update = True
                print(f"Updating team name: {db_team_name} -> {team_name} (ID: {team_id})")
            if crest_url and crest_url != db_crest:
                needs_update = True
                print(f"Updating team crest for: {team_name} (ID: {team_id})")

            if needs_update:
                cursor.execute(
                    "UPDATE Teams SET TeamName = ?, Crest = ? WHERE TeamID = ?",
                    (team_name, crest_url, team_id)
                )
                conn.commit()
        else:
            print(f"Inserting new team into Teams: {team_name} (ID: {team_id})")
            cursor.execute(
                "INSERT INTO Teams (TeamID, TeamName, Crest) VALUES (?, ?, ?)",
                (team_id, team_name, crest_url)
            )
            cursor.execute("SELECT TeamID FROM Standings WHERE TeamID = ?", (team_id,))
            if not cursor.fetchone():
                print(f"Inserting new team into Standings: {team_name} (ID: {team_id})")
                cursor.execute("INSERT INTO Standings (TeamID) VALUES (?)", (team_id,))
            conn.commit()
        return True
    except Exception as ex:
        print(f"Error processing team {team_name} (ID: {team_id}): {ex}")
        conn.rollback()
        return False

# --- Fetch data from API ---
print(f"Fetching match data from API: {API_MATCHES_URL}...")
try:
    response = requests.get(API_MATCHES_URL, headers=headers, timeout=30)
    response.raise_for_status()
    data = response.json()
    print(f"API data fetched successfully. Matches found: {len(data.get('matches', []))}")
except requests.exceptions.RequestException as api_err:
    print(f"API call error: {api_err}")
    data = {"matches": []}

# --- Function: get_or_insert_player ---
def get_or_insert_player(player_id, player_name, team_id):
    if not player_id or not player_name or not team_id:
        print(f"SKIPPING Player: Invalid ID ({player_id}), Name ({player_name}), or TeamID ({team_id}).")
        return False

    try:
        cursor.execute("SELECT PlayerID, PlayerName, TeamID FROM Players WHERE PlayerID = ?", (player_id,))
        player_row = cursor.fetchone()

        if player_row:
            db_player_id, db_player_name, db_team_id = player_row

            update_fields = []
            params = []
            if player_name and player_name != db_player_name:
                update_fields.append("PlayerName = ?")
                params.append(player_name)
                print(f"Updating player name: {db_player_name} -> {player_name} (ID: {player_id})")
            if team_id and team_id != db_team_id:
                update_fields.append("TeamID = ?")
                params.append(team_id)
                print(f"Updating player team: {db_team_id} -> {team_id} for Player: {player_name} (ID: {player_id})")

            if update_fields:
                params.append(player_id)
                sql = f"UPDATE Players SET {', '.join(update_fields)} WHERE PlayerID = ?"
                cursor.execute(sql, tuple(params))
                conn.commit()
        else:
            print(f"Inserting new player: {player_name} (ID: {player_id}, TeamID: {team_id})")
            cursor.execute(
                "INSERT INTO Players (PlayerID, PlayerName, TeamID, Position) VALUES (?, ?, ?, NULL)",
                (player_id, player_name, team_id)
            )
            conn.commit()
        return True
    except Exception as ex:
        print(f"!!! Error processing player {player_name} (ID: {player_id}): {ex}")
        try:
            conn.rollback()
        except Exception as rb_ex:
            print(f"!!! Error during rollback for player {player_id}: {rb_ex}")
        return False

# --- Function: update_top_scorers ---
def update_top_scorers(conn, cursor, header2):
    print("\n--- Updating Top Scorers ---")
    print(f"Fetching scorer data from API: {API_SCORER_URL}...")
    try:
        response = requests.get(API_SCORER_URL, headers=header2, params=scorers_params, timeout=45, data=payload)
        response.raise_for_status()
        data = response.json()
        scorers = data.get('scorers', [])
        print(f"API scorer data fetched successfully. Scorers found: {len(scorers)}")

        if not scorers:
            print("No scorers found in API response. Skipping update.")
            return

        print("Clearing existing TopScorers table...")
        try:
            # Use TRUNCATE if possible, otherwise DELETE
            # cursor.execute("TRUNCATE TABLE TopScorers")
            cursor.execute("DELETE FROM TopScorers")
            conn.commit()
            print("TopScorers table cleared.")
        except Exception as del_ex:
            print(f"!!! Error clearing TopScorers table: {del_ex}. Attempting rollback.")
            try: conn.rollback()
            except Exception: pass
            return

        scorers_inserted_count = 0
        for scorer_entry in scorers:
            player_data = scorer_entry.get('player')
            team_data = scorer_entry.get('team')
            goals = scorer_entry.get('goals')
            assists = scorer_entry.get('assists')
            played_matches = scorer_entry.get('playedMatches')

            if not player_data or not team_data or goals is None:
                print(f"SKIPPING Scorer Entry: Missing crucial data. Data: {scorer_entry}")
                continue

            player_id = player_data.get('id')
            player_name = player_data.get('name')
            team_id = team_data.get('id')
            team_name = team_data.get('name')
            team_crest = team_data.get('crest')

            if not player_id or not team_id:
                 print(f"SKIPPING Scorer Entry: Missing Player ID or Team ID. Data: {scorer_entry}")
                 continue

            if not get_or_insert_team(team_id, team_name, team_crest):
                 print(f"Failed team process for scorer {player_name}. Skipping.")
                 continue

            if not get_or_insert_player(player_id, player_name, team_id):
                print(f"Failed player process for scorer {player_name}. Skipping.")
                continue

            try:
                print(f"Inserting scorer: {player_name} (Team: {team_name}, Goals: {goals})")
                cursor.execute("""
                    INSERT INTO TopScorers (PlayerID, TeamID, Goals, Assists, PlayedMatches, LastUpdated)
                    VALUES (?, ?, ?, ?, ?, GETUTCDATE())
                """, (player_id, team_id, goals, assists, played_matches))
                scorers_inserted_count += 1

            except pyodbc.IntegrityError as ie:
                 print(f"!!! Integrity Error inserting scorer PlayerID {player_id}: {ie}. Skipping.")
                 conn.rollback()
            except Exception as ins_ex:
                print(f"!!! Error inserting scorer PlayerID {player_id}: {ins_ex}")
                conn.rollback()

        if scorers_inserted_count > 0:
            try:
                conn.commit()
                print(f"Successfully inserted {scorers_inserted_count} scorers.")
            except Exception as final_commit_ex:
                 print(f"!!! Error during final commit for TopScorers: {final_commit_ex}")
                 try: conn.rollback()
                 except Exception: pass

    except requests.exceptions.RequestException as api_err:
        print(f"!!! API call error for scorers: {api_err}")
    except Exception as e:
        print(f"!!! An unexpected error occurred during scorer update: {e}")
        try:
            conn.rollback()
            print("Rolled back changes due to error in update_top_scorers.")
        except Exception: pass

    print("--- Top Scorers Update Finished ---")


print(f"Fetching match data from API: {API_MATCHES_URL}...")
try:
    response = requests.get(API_MATCHES_URL, headers=headers, timeout=30)
    response.raise_for_status()
    data = response.json()
    print(f"API data fetched successfully. Matches found: {len(data.get('matches', []))}")
except requests.exceptions.RequestException as api_err:
    print(f"API call error: {api_err}")
    data = {"matches": []}

# --- Process Match Data ---
matches_processed = 0
matches_inserted = 0
matches_updated = 0
matches_skipped_no_change = 0
matches_skipped_invalid = 0

for match in data.get("matches", []):
    matches_processed += 1
    match_id = match.get("id")
    match_date_time_str = match.get("utcDate")

    if not match_id or not match_date_time_str:
        print(f"SKIPPING: Match ID or Date is missing. Data: {match}")
        matches_skipped_invalid += 1
        continue

    try:
        match_date_time = datetime.datetime.fromisoformat(match_date_time_str.replace('Z', '+00:00'))
    except ValueError:
        print(f"SKIPPING Match ID:{match_id}: Invalid datetime format: {match_date_time_str}")
        matches_skipped_invalid += 1
        continue

    home_team_data = match.get("homeTeam")
    away_team_data = match.get("awayTeam")

    home_team_id = home_team_data.get("id") if home_team_data else None
    away_team_id = away_team_data.get("id") if away_team_data else None
    home_team_name = home_team_data.get("name") if home_team_data else None
    away_team_name = away_team_data.get("name") if away_team_data else None
    home_crest = home_team_data.get("crest") if home_team_data else None
    away_crest = away_team_data.get("crest") if away_team_data else None

    stage_api = match.get("stage", "Unknown")
    stadium = "N/A"
    status_api = match.get("status", "SCHEDULED").upper()

    if status_api in {"IN_PLAY", "PAUSED"}:
        status_db = "Live"
    elif status_api == "FINISHED":
        status_db = "Finished"
    else:
        status_db = "Scheduled"

    score_data = match.get("score", {}).get("fullTime", {})
    home_score = score_data.get("home")
    away_score = score_data.get("away")

    if status_db == "Scheduled":
        home_score, away_score = None, None

    if home_team_id and home_team_name:
        get_or_insert_team(home_team_id, home_team_name, home_crest)
    if away_team_id and away_team_name:
        get_or_insert_team(away_team_id, away_team_name, away_crest)

    try:
        current_time = datetime.datetime.utcnow()
        cursor.execute("SELECT MatchID FROM Matches WHERE MatchID = ?", (match_id,))
        exists = cursor.fetchone()

        if exists:
            print(f"Updating existing match ID:{match_id} ({stage_api} - {status_db})")
            cursor.execute(
                """
                UPDATE Matches
                SET Status = ?, HomeScore = ?, AwayScore = ?, LastUpdated = ?,
                    MatchDateTime = ?, Stage = ?, Stadium = ?,
                    HomeTeamID = ?, AwayTeamID = ?
                WHERE MatchID = ?
                """,
                (status_db, home_score, away_score, current_time,
                 match_date_time, stage_api, stadium,
                 home_team_id, away_team_id, match_id)
            )
            if cursor.rowcount > 0:
                matches_updated += 1
            else:
                matches_skipped_no_change += 1
        else:
            home_team_display = home_team_name if home_team_name else "TBD"
            away_team_display = away_team_name if away_team_name else "TBD"
            print(f"Inserting new match ID:{match_id}: {home_team_display} vs {away_team_display} ({stage_api} - {status_db})")
            cursor.execute(
                """
                INSERT INTO Matches
                    (MatchID, MatchDateTime, HomeTeamID, AwayTeamID, Stage, Stadium, Status, HomeScore, AwayScore, LastUpdated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (match_id, match_date_time,
                 home_team_id, away_team_id,
                 stage_api, stadium, status_db,
                 home_score, away_score,
                 current_time)
            )
            matches_inserted += 1
        conn.commit()

    except Exception as ex:
        print(f"Error processing match ID:{match_id}: {ex}")
        conn.rollback()
        matches_skipped_invalid += 1

print("--- Match Processing Finished ---")

# --- Call the scorer update function ---
if conn and cursor: # Only run if connection is valid
    update_top_scorers(conn, cursor, header2)
else:
    print("Skipping scorer update due to database connection issue.")

# --- Close connection ---
cursor.close()
conn.close()

print("\n--- Summary ---")
print(f"Total matches from API processed: {matches_processed}")
print(f"New matches inserted: {matches_inserted}")
print(f"Matches updated: {matches_updated}")
print(f"Matches skipped (no change): {matches_skipped_no_change}")
print(f"Matches skipped (invalid): {matches_skipped_invalid}")
print(" Data update process completed!")