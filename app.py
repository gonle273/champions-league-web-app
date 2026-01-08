from flask import (Flask, render_template, url_for, abort, jsonify, request,
                   flash, redirect, session, Blueprint)
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, IntegerField, HiddenField
from wtforms.validators import DataRequired, Email, EqualTo, ValidationError, Length, NumberRange
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import pyodbc
from datetime import datetime, timezone, timedelta # datetime is needed for 'now'
from collections import defaultdict
from zoneinfo import ZoneInfo
import subprocess
import os
import sys
import time
import atexit
from dotenv import load_dotenv

load_dotenv()
from apscheduler.schedulers.background import BackgroundScheduler

# --- CẤU HÌNH ---
ODBC_DRIVER = os.getenv("ODBC_DRIVER")
DB_SERVER = os.getenv("DB_SERVER")
DB_DATABASE = os.getenv("DB_DATABASE")

TARGET_STAGE_FOR_STANDINGS = "LEAGUE_STAGE"
KNOCKOUT_STAGES_ORDER = ['PLAYOFFS', 'LAST_16', 'QUARTER_FINALS', 'SEMI_FINALS', 'FINAL']

# ---vvv--- This is the correct, recommended approach ---vvv---
try:
    # Requires: from zoneinfo import ZoneInfo at the top of the file
    # Requires: pip install tzdata (especially on non-Windows)
    VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh") # Use standard IANA identifier
    print("--- Timezone set using ZoneInfo('Asia/Ho_Chi_Minh') ---") # Optional confirmation
except Exception as e:
    print(f"!!! WARNING: Could not load ZoneInfo('Asia/Ho_Chi_Minh'), falling back to fixed UTC+7 offset. Error: {e}")
    print("!!! Ensure 'tzdata' package is installed (`pip install tzdata`) for proper timezone support.")
    # Fallback if ZoneInfo fails or tzdata is missing
    VIETNAM_TZ = timezone(timedelta(hours=7))
    print("--- Timezone set using fixed UTC+7 offset (fallback) ---") # Optional confirmation

# Use absolute paths or ensure these are correct relative to where app.py runs
APP_DIR = os.path.dirname(os.path.abspath(__file__)) # Directory of app.py
UPDATE_SCRIPT_PATH_PYTHON = os.path.join(APP_DIR, "Futbol.py") # r"D:\Users\MSSQL16.MSSQLSERVER02\Project Tin\Futbol.py"
UPDATE_SCRIPT_PATH_SQL = os.path.join(APP_DIR, "udate_standings_finished.sql") # r"D:\Users\MSSQL16.MSSQLSERVER02\Project Tin\udate_standings_finished.sql"

SQLCMD_PATH = "sqlcmd" # Assumes sqlcmd is in the system's PATH
POINTS_FOR_EXACT_SCORE = 50
PREDICTION_LOCK_HOURS = 1
UPDATE_INTERVAL_MINUTES = 1 # Set interval (e.g., 1 for every minute, 60 for hourly)

# --- KHỞI TẠO FLASK APP ---
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv("FLASK_SECRET_KEY")
# <<< ADD CSRF PROTECTION CONFIG >>>
app.config['WTF_CSRF_ENABLED'] = True
from flask_wtf.csrf import CSRFProtect
csrf = CSRFProtect()
csrf.init_app(app)

# --- CẤU HÌNH FLASK-LOGIN ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' # Route name for the login page
login_manager.login_message = "Vui lòng đăng nhập để truy cập trang này."
login_manager.login_message_category = "warning"

# --- CONTEXT PROCESSOR FOR TEMPLATES ---
@app.context_processor
def inject_now():
    """Makes the 'now' function (datetime.now) available to all templates."""
    return {'now': datetime.now}
# --- END CONTEXT PROCESSOR ---

# --- USER MODEL (Update) ---
class User(UserMixin):
    # <<< ADDED is_admin parameter >>>
    def __init__(self, id, username, email, password_hash, points_balance, is_admin=False):
        self.id = id
        self.username = username
        self.email = email
        self.password_hash = password_hash
        self.points_balance = points_balance
        # <<< Store the admin flag >>>
        self.is_admin = bool(is_admin) # Ensure it's a boolean

    # set_password and check_password are not needed on the model instance itself
    # Hashing/Checking is done elsewhere (add_db_user, login route)

# --- HÀM TẢI USER CHO FLASK-LOGIN (Update) ---
@login_manager.user_loader
@login_manager.user_loader
def load_user(user_id):
    # --- Debug Print (Load User) ---
    print(f"--- DEBUG [load_user]: Attempting to load user_id: {user_id} ---")
    # -----------------------------
    conn = get_db_conn()
    user = None
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT UserID, Username, Email, PasswordHash, PointsBalance, is_admin FROM Users WHERE UserID = ?", (int(user_id),))
                row = cursor.fetchone()
                if row:
                    user = User(id=row.UserID, username=row.Username, email=row.Email,
                                password_hash=row.PasswordHash, points_balance=row.PointsBalance,
                                is_admin=row.is_admin)
                    # --- Debug Print (Load User Success) ---
                    print(f"--- DEBUG [load_user]: Successfully loaded UserID: {user.id}, Username: {user.username} ---")
                    # ---------------------------------------
                else:
                    # --- Debug Print (Load User Fail) ---
                    print(f"--- DEBUG [load_user]: No user found for user_id: {user_id} ---")
                    # ------------------------------------
        except Exception as e:
            print(f"!!! Lỗi khi tải user (ID: {user_id}): {e}")
        finally:
            if conn: conn.close()
    return user

# --- CÁC HÀM HELPER DATABASE KHÁC (cho Users - Update) ---
def find_user_by_username(username):
    conn = get_db_conn()
    user = None
    if conn:
        try:
            with conn.cursor() as cursor:
                # <<< ADD is_admin to SELECT list >>>
                cursor.execute("SELECT UserID, Username, Email, PasswordHash, PointsBalance, is_admin FROM Users WHERE Username = ?", (username,))
                row = cursor.fetchone()
                if row:
                    # <<< Pass is_admin to User constructor >>>
                    user = User(id=row.UserID, username=row.Username, email=row.Email,
                                password_hash=row.PasswordHash, points_balance=row.PointsBalance,
                                is_admin=row.is_admin)
        except Exception as e:
             print(f"!!! Lỗi khi tìm user (Username: {username}): {e}")
        finally:
            if conn: conn.close()
    return user

def find_user_by_email(email):
    # (Also updated to include is_admin)
    conn = get_db_conn()
    user = None
    if conn:
        try:
            with conn.cursor() as cursor:
                 # <<< ADD is_admin to SELECT list >>>
                cursor.execute("SELECT UserID, Username, Email, PasswordHash, PointsBalance, is_admin FROM Users WHERE Email = ?", (email,))
                row = cursor.fetchone()
                if row:
                     # <<< Pass is_admin to User constructor >>>
                     user = User(id=row.UserID, username=row.Username, email=row.Email,
                                 password_hash=row.PasswordHash, points_balance=row.PointsBalance,
                                 is_admin=row.is_admin)
        except Exception as e:
             print(f"!!! Lỗi khi tìm user (Email: {email}): {e}")
        finally:
            if conn: conn.close()
    return user

# Add user function remains mostly the same, users are not admin by default
def add_db_user(username, email, password):
    hashed_password = generate_password_hash(password)
    conn = get_db_conn()
    new_user_id = None
    if conn:
        try:
            with conn.cursor() as cursor:
                # is_admin defaults to 0 in the DB
                cursor.execute(
                    "INSERT INTO Users (Username, Email, PasswordHash, PointsBalance) OUTPUT INSERTED.UserID VALUES (?, ?, ?, 0)",
                    (username, email, hashed_password)
                )
                result = cursor.fetchone()
                if result: new_user_id = result[0]
                conn.commit()
        except pyodbc.IntegrityError as ie:
             print(f"!!! Lỗi Integrity khi thêm user (Username: {username}, Email: {email}): {ie}")
             if conn: conn.rollback() # Rollback on integrity error
        except Exception as e:
            print(f"!!! Lỗi DB khi thêm user (Username: {username}): {e}")
            if conn: conn.rollback() # Rollback on general error
        finally:
            if conn: conn.close()
    if new_user_id:
        return load_user(new_user_id) # Load the full user object
    return None

# --- WTFORMS ---
# (LoginForm, RegistrationForm, PredictionForm definitions remain the same)
class LoginForm(FlaskForm):
    username = StringField('Account Name:', validators=[DataRequired(message="Vui lòng nhập tên đăng nhập.")])
    password = PasswordField('Password:', validators=[DataRequired(message="Vui lòng nhập mật khẩu.")])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Log In')

class RegistrationForm(FlaskForm):
    username = StringField('Account Name:', validators=[
        DataRequired(message="Vui lòng nhập tên đăng nhập."),
        Length(min=4, max=25, message="Tên đăng nhập phải từ 4 đến 25 ký tự.")
    ])
    email = StringField('Email:', validators=[
        DataRequired(message="Vui lòng nhập email."),
        Email(message="Địa chỉ email không hợp lệ.")
    ])
    password = PasswordField('Password:', validators=[
        DataRequired(message="Vui lòng nhập mật khẩu."),
        Length(min=6, message="Mật khẩu phải có ít nhất 6 ký tự.")
    ])
    confirm_password = PasswordField('Confirm Password:', validators=[
        DataRequired(message="Vui lòng xác nhận mật khẩu."),
        EqualTo('password', message="Mật khẩu xác nhận không khớp.")
    ])
    submit = SubmitField('Register')

    def validate_username(self, username):
        user = find_user_by_username(username.data)
        if user:
            raise ValidationError('Tên đăng nhập này đã được sử dụng. Vui lòng chọn tên khác.')

    def validate_email(self, email):
        user = find_user_by_email(email.data)
        if user:
            raise ValidationError('Địa chỉ email này đã được sử dụng. Vui lòng chọn email khác.')

class PredictionForm(FlaskForm):
    match_id = HiddenField('Match ID') # Correctly use HiddenField
    home_score = IntegerField('Tỷ số đội nhà', validators=[
        DataRequired(message="Nhập tỷ số đội nhà."),
        NumberRange(min=0, max=99, message="Tỷ số phải từ 0-99.")
        ])
    away_score = IntegerField('Tỷ số đội khách', validators=[
        DataRequired(message="Nhập tỷ số đội khách."),
        NumberRange(min=0, max=99, message="Tỷ số phải từ 0-99.")
        ])
    submit = SubmitField('Gửi dự đoán')

# --- DATABASE CONNECTION & HELPERS ---
# ... (Include the full implementations of get_db_conn, rows_to_dict_list, convert_to_vietnam_time) ...
# ... (Include the full implementations of get_standings_data, get_team_data, get_matches_for_team) ...
# ... (Include the full implementations of get_scheduled_matches_data, get_structured_knockout_data) ...
# ... (Include the full implementations of get_active_rewards, get_user_points, get_predictable_matches) ...
# ... (Include the full implementations of get_user_predictions, add_prediction, redeem_reward, evaluate_predictions) ...
def get_db_conn():
    conn_str = None
    try:
        conn_str = (f"DRIVER={ODBC_DRIVER};SERVER={DB_SERVER};DATABASE={DB_DATABASE};Trusted_Connection=yes;")
        conn = pyodbc.connect(conn_str)
        return conn
    except pyodbc.Error as ex:
        sqlstate = ex.args[0] if ex.args else 'N/A'
        print(f"!!! Lỗi kết nối Database (pyodbc): SQLSTATE={sqlstate}, Lỗi: {ex}")
        return None
    except Exception as e:
        print(f"!!! Lỗi không xác định khi kết nối Database (pyodbc): {e}")
        return None

def rows_to_dict_list(cursor):
    try:
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    except Exception as e:
        print(f"!!! Lỗi khi chuyển rows sang dict list: {e}")
        return []
# --- (Make sure ALL other required helper functions are implemented here) ---
# --- For brevity, implementations are omitted but they should be present ---
def convert_to_vietnam_time(utc_dt):
    # ... (Implementation from previous code) ...
    if isinstance(utc_dt, datetime):
        if utc_dt.tzinfo is None:
            utc_dt = utc_dt.replace(tzinfo=timezone.utc)
        try: return utc_dt.astimezone(VIETNAM_TZ)
        except Exception as e: print(f"!!! Lỗi khi chuyển đổi timezone: {e}"); return utc_dt
    return None
def get_standings_data():
    # ... (Implementation from previous code) ...
    conn = get_db_conn(); standings_list = [];
    if conn:
        try:
            with conn.cursor() as cursor:
                query = "SELECT s.TeamID, t.TeamName, t.Crest, s.MatchesPlayed, s.Wins, s.Draws, s.Losses, s.Points, s.GoalsFor, s.GoalsAgainst, s.GoalDifference FROM Standings s JOIN Teams t ON s.TeamID = t.TeamID ORDER BY s.Points DESC, s.GoalDifference DESC, s.GoalsFor DESC, t.TeamName ASC;"
                cursor.execute(query); standings_list = rows_to_dict_list(cursor)
        except Exception as e: print(f"!!! Lỗi khi query bảng xếp hạng (pyodbc): {e}")
        finally: conn.close()
    return standings_list
# ... (Include get_team_data, get_matches_for_team, etc. implementations) ...
def get_team_data(team_id):
    # ... (Implementation) ...
    conn = get_db_conn(); team_info = None;
    if conn:
        try:
            with conn.cursor() as cursor:
                query = "SELECT TeamID, TeamName, Crest FROM Teams WHERE TeamID = ?"; cursor.execute(query, (team_id,)); row = cursor.fetchone()
                if row: columns = [c[0] for c in cursor.description]; team_info = dict(zip(columns, row))
        except Exception as e: print(f"!!! Lỗi khi query thông tin đội {team_id} (pyodbc): {e}")
        finally: conn.close()
    return team_info
# ...(Add other functions here)...
def get_matches_for_team(team_id):
    conn = get_db_conn(); matches_list = []
    if conn:
        try:
            with conn.cursor() as cursor:
                query = "SELECT m.MatchID, m.HomeTeamID, m.AwayTeamID, ht.TeamName AS HomeTeamName, ht.Crest AS HomeTeamCrest, aw.TeamName AS AwayTeamName, aw.Crest AS AwayTeamCrest, m.HomeScore, m.AwayScore, m.MatchDateTime, m.Stage, m.Status FROM Matches m LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID WHERE m.HomeTeamID = ? OR m.AwayTeamID = ? ORDER BY m.MatchDateTime DESC;"
                cursor.execute(query, (team_id, team_id)); matches_list_raw = rows_to_dict_list(cursor)
            default_crest_path = 'images/default_crest.png'
            for match in matches_list_raw:
                match['MatchDateTime'] = convert_to_vietnam_time(match.get('MatchDateTime'))
                match['HomeTeamName'] = match.get('HomeTeamName', 'TBD'); match['AwayTeamName'] = match.get('AwayTeamName', 'TBD')
                match['HomeTeamCrest'] = match.get('HomeTeamCrest') or default_crest_path; match['AwayTeamCrest'] = match.get('AwayTeamCrest') or default_crest_path
            matches_list = matches_list_raw
        except Exception as e: print(f"!!! Lỗi khi query/convert trận đấu của đội {team_id} (pyodbc): {e}")
        finally: conn.close()
    return matches_list
def get_scheduled_matches_data():
     conn = get_db_conn(); scheduled_list = []
     if conn:
         try:
             with conn.cursor() as cursor:
                 query = "SELECT m.MatchID, ht.TeamName AS HomeTeamName, ht.Crest AS HomeTeamCrest, aw.TeamName AS AwayTeamName, aw.Crest AS AwayTeamCrest, m.MatchDateTime, m.Stage FROM Matches m JOIN Teams ht ON m.HomeTeamID = ht.TeamID JOIN Teams aw ON m.AwayTeamID = aw.TeamID WHERE m.Status = 'Scheduled' ORDER BY m.MatchDateTime ASC;"
                 cursor.execute(query); scheduled_list_raw = rows_to_dict_list(cursor)
             default_crest_path = 'images/default_crest.png'
             for match in scheduled_list_raw:
                 match['MatchDateTime'] = convert_to_vietnam_time(match.get('MatchDateTime'))
                 match['HomeTeamCrest'] = match.get('HomeTeamCrest') or default_crest_path; match['AwayTeamCrest'] = match.get('AwayTeamCrest') or default_crest_path
             scheduled_list = scheduled_list_raw
         except Exception as e: print(f"!!! Lỗi khi query/convert trận scheduled (pyodbc): {e}")
         finally: conn.close()
     return scheduled_list
def get_structured_knockout_data():
    conn = get_db_conn(); grouped_pairings = defaultdict(list)
    if conn:
        try:
            with conn.cursor() as cursor:
                query = f"SELECT m.MatchID, m.HomeTeamID, m.AwayTeamID, ht.TeamName AS HomeTeamName, ht.Crest AS HomeTeamCrest, aw.TeamName AS AwayTeamName, aw.Crest AS AwayTeamCrest, m.HomeScore, m.AwayScore, m.MatchDateTime, m.Stage, m.Status FROM Matches m LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID WHERE m.Stage != ? ORDER BY CASE m.Stage WHEN 'PLAYOFFS' THEN 1 WHEN 'LAST_16' THEN 2 WHEN 'QUARTER_FINALS' THEN 3 WHEN 'SEMI_FINALS' THEN 4 WHEN 'FINAL' THEN 5 ELSE 6 END, m.MatchDateTime ASC;"
                cursor.execute(query, (TARGET_STAGE_FOR_STANDINGS,)); all_knockout_matches_raw = rows_to_dict_list(cursor)
            unique_pairings_found = {}; default_crest_path = 'images/default_crest.png'
            for match in all_knockout_matches_raw:
                match['MatchDateTime'] = convert_to_vietnam_time(match.get('MatchDateTime'))
                match['HomeTeamName'] = match.get('HomeTeamName', "TBD"); match['AwayTeamName'] = match.get('AwayTeamName', "TBD")
                match['HomeTeamCrest'] = match.get('HomeTeamCrest') or default_crest_path; match['AwayTeamCrest'] = match.get('AwayTeamCrest') or default_crest_path
                stage = match['Stage']
                if not match.get('HomeTeamID') or not match.get('AwayTeamID'): continue
                try: team1_id = int(match['HomeTeamID']); team2_id = int(match['AwayTeamID'])
                except (ValueError, TypeError): continue
                min_id = min(team1_id, team2_id); max_id = max(team1_id, team2_id); pairing_key = f"{stage}_{min_id}_{max_id}"
                if pairing_key not in unique_pairings_found:
                    pairing_data = {"team1": {"id": min_id, "name": match['HomeTeamName'] if team1_id == min_id else match['AwayTeamName'], "crest": match['HomeTeamCrest'] if team1_id == min_id else match['AwayTeamCrest']}, "team2": {"id": max_id, "name": match['AwayTeamName'] if team1_id == min_id else match['HomeTeamName'], "crest": match['AwayTeamCrest'] if team1_id == min_id else match['HomeTeamCrest']}}
                    unique_pairings_found[pairing_key] = {"stage": stage, "data": pairing_data}
            for unique_pairing in unique_pairings_found.values(): grouped_pairings[unique_pairing["stage"]].append(unique_pairing["data"])
        except pyodbc.Error as db_err: print(f"!!! Lỗi DB (pyodbc) khi lấy dữ liệu knockout: {db_err}")
        except Exception as e: print(f"!!! Lỗi chung khi xử lý dữ liệu knockout: {e}")
        finally: conn.close()
    return dict(grouped_pairings)
def get_active_rewards():
    # ... (Implementation from previous code) ...
    conn = get_db_conn(); rewards = []; default_image_path = 'images/rewards/default_reward.png'
    if conn:
        try:
            with conn.cursor() as cursor:
                query = "SELECT RewardID, Name, Description, PointCost, Stock, ImagePath FROM Rewards WHERE IsActive = 1 ORDER BY PointCost ASC;"
                cursor.execute(query); rewards_raw = rows_to_dict_list(cursor)
                for reward in rewards_raw: reward['ImagePath'] = reward.get('ImagePath') or default_image_path
                rewards = rewards_raw
        except Exception as e: print(f"!!! Lỗi khi lấy danh sách phần thưởng: {e}")
        finally: conn.close()
    return rewards
def get_user_points(user_id):
    # ... (Implementation from previous code) ...
    conn = get_db_conn(); points = 0
    if conn and user_id:
        try:
            with conn.cursor() as cursor: cursor.execute("SELECT PointsBalance FROM Users WHERE UserID = ?", (user_id,)); row = cursor.fetchone()
            if row: points = row[0]
        except Exception as e: print(f"!!! Lỗi khi lấy điểm user {user_id}: {e}")
        finally: conn.close()
    return points
def get_predictable_matches(user_id):
    # ... (Implementation from previous code, including crest handling) ...
     conn = get_db_conn(); matches_list = []; default_crest_path = 'images/default_crest.png'
     if conn and user_id:
         try:
             with conn.cursor() as cursor:
                 lock_time_utc = datetime.now(timezone.utc) + timedelta(hours=PREDICTION_LOCK_HOURS) - timedelta(minutes=5)
                 query = "SELECT m.MatchID, ht.TeamName AS HomeTeamName, ht.Crest AS HomeTeamCrest, aw.TeamName AS AwayTeamName, aw.Crest AS AwayTeamCrest, m.MatchDateTime, m.Stage FROM Matches m LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID WHERE m.Status = 'Scheduled' AND m.MatchDateTime > ? AND m.HomeTeamID IS NOT NULL AND m.AwayTeamID IS NOT NULL AND NOT EXISTS ( SELECT 1 FROM Predictions p WHERE p.UserID = ? AND p.MatchID = m.MatchID ) ORDER BY m.MatchDateTime ASC;"
                 cursor.execute(query, (lock_time_utc, user_id)); matches_list_raw = rows_to_dict_list(cursor)
             for match in matches_list_raw:
                 match['MatchDateTime'] = convert_to_vietnam_time(match.get('MatchDateTime'))
                 match['HomeTeamName'] = match.get('HomeTeamName', 'TBD'); match['AwayTeamName'] = match.get('AwayTeamName', 'TBD')
                 match['HomeTeamCrest'] = match.get('HomeTeamCrest') or default_crest_path; match['AwayTeamCrest'] = match.get('AwayTeamCrest') or default_crest_path
             matches_list = matches_list_raw
         except Exception as e: print(f"!!! Lỗi khi lấy trận đấu để dự đoán (user {user_id}): {e}")
         finally: conn.close()
     return matches_list
# In app.py

def get_user_predictions(user_id):
    # --- Debug Print 1 ---
    print(f"--- DEBUG [get_user_predictions]: Called with UserID: {user_id}, Type: {type(user_id)} ---")
    # --------------------
    conn = get_db_conn()
    predictions_list = []
    if conn and user_id: # Make sure user_id is not None or 0 if those are invalid
        try:
            with conn.cursor() as cursor:
                query = """
                    SELECT
                        p.PredictionID, p.UserID, u.Username, p.MatchID,
                        ht.TeamName AS HomeTeamName, aw.TeamName AS AwayTeamName,
                        ht.Crest AS HomeTeamCrest, aw.Crest AS AwayTeamCrest,
                        p.PredictedHomeScore, p.PredictedAwayScore,
                        m.MatchDateTime, m.Status AS MatchStatus, m.HomeScore, m.AwayScore,
                        p.PredictionTime, p.PointsAwarded, p.IsEvaluated
                    FROM Predictions p
                    JOIN Users u ON p.UserID = u.UserID
                    JOIN Matches m ON p.MatchID = m.MatchID
                    LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID
                    LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID
                    WHERE p.UserID = ?
                    ORDER BY m.MatchDateTime DESC, p.PredictionTime DESC;
                """
                # --- Debug Print 2 ---
                print(f"--- DEBUG [get_user_predictions]: Executing query for UserID: {user_id} ---")
                # --------------------
                cursor.execute(query, (user_id,))
                predictions_list_raw = rows_to_dict_list(cursor)
                # --- Debug Print 3 ---
                print(f"--- DEBUG [get_user_predictions]: Fetched {len(predictions_list_raw)} raw rows from DB for UserID: {user_id} ---")
                # --- Debug Print 4 (Optional - show actual data) ---
                # print(f"--- DEBUG [get_user_predictions]: Raw data: {predictions_list_raw} ---")
                # ----------------------------------------------------

            # Processing loop (ensure errors here don't wipe the list)
            processed_list = []
            default_crest_path = 'images/default_crest.png'
            for pred in predictions_list_raw:
                try:
                    # Convert MatchDateTime safely
                    original_match_dt = pred.get('MatchDateTime')
                    converted_match_dt = convert_to_vietnam_time(original_match_dt)
                    pred['MatchDateTime'] = converted_match_dt

                    # Convert PredictionTime safely
                    original_pred_dt = pred.get('PredictionTime')
                    converted_pred_dt = convert_to_vietnam_time(original_pred_dt)
                    pred['PredictionTime'] = converted_pred_dt

                    pred['HomeTeamCrest'] = pred.get('HomeTeamCrest') or default_crest_path
                    pred['AwayTeamCrest'] = pred.get('AwayTeamCrest') or default_crest_path
                    processed_list.append(pred) # Add to new list only if processing succeeds
                except Exception as proc_err:
                    print(f"--- DEBUG [get_user_predictions]: Error processing prediction row {pred.get('PredictionID')}: {proc_err} ---")
                    # Skip this row if processing fails

            predictions_list = processed_list # Assign the successfully processed list

        except Exception as e:
            print(f"!!! Lỗi DB khi lấy/xử lý dự đoán của user {user_id}: {e}")
        finally:
            if conn: conn.close()
    else:
         print(f"--- DEBUG [get_user_predictions]: Skipping DB query - No connection or invalid user_id ({user_id}) ---")

    # --- Debug Print 5 ---
    print(f"--- DEBUG [get_user_predictions]: Returning {len(predictions_list)} predictions for UserID: {user_id} ---")
    # --------------------
    return predictions_list

def add_prediction(user_id, match_id, home_score, away_score):
    # ... (Implementation from previous code, including timezone fix) ...
    conn = get_db_conn(); success = False; message = "Lỗi không xác định."
    if not (conn and user_id and match_id is not None and isinstance(home_score, int) and isinstance(away_score, int)): return False, "Thiếu thông tin hoặc dữ liệu không hợp lệ."
    try:
        with conn.cursor() as cursor:
            lock_time_utc = datetime.now(timezone.utc) + timedelta(hours=PREDICTION_LOCK_HOURS); cursor.execute("SELECT Status, MatchDateTime FROM Matches WHERE MatchID = ?", (match_id,)); match_info = cursor.fetchone()
            if not match_info: message = "Trận đấu không tồn tại."
            elif match_info.Status != 'Scheduled': message = "Trận đấu không còn ở trạng thái Scheduled."
            else:
                match_datetime_from_db = match_info.MatchDateTime
                match_datetime_aware = match_datetime_from_db.replace(tzinfo=timezone.utc) if match_datetime_from_db.tzinfo is None else match_datetime_from_db
                if match_datetime_aware <= lock_time_utc: message = f"Đã quá hạn dự đoán (khóa trước {PREDICTION_LOCK_HOURS} giờ)."
                else: cursor.execute("INSERT INTO Predictions (UserID, MatchID, PredictedHomeScore, PredictedAwayScore, PredictionTime, IsEvaluated) VALUES (?, ?, ?, ?, GETUTCDATE(), 0)", (user_id, match_id, home_score, away_score)); conn.commit(); success = True; message = "Dự đoán đã được lưu thành công!"
    except pyodbc.IntegrityError: message = "Bạn đã dự đoán cho trận đấu này rồi."; conn.rollback()
    except Exception as e: message = f"Lỗi khi lưu dự đoán: {e}" if not(isinstance(e, TypeError) and "can't compare" in str(e)) else "Lỗi khi so sánh thời gian."; print(f"!!! Lỗi DB/Logic khi thêm dự đoán (user {user_id}, match {match_id}): {e}"); conn.rollback()
    finally: conn.close()
    return success, message
def redeem_reward(user_id, reward_id):
     # ... (Implementation from previous code) ...
    conn = get_db_conn(); success = False; message = "Lỗi không xác định."
    if not (conn and user_id and reward_id): return False, "Thiếu thông tin UserID hoặc RewardID."
    try:
        conn.autocommit = False; cursor = conn.cursor()
        cursor.execute("SELECT PointCost, Stock, Name FROM Rewards WITH (UPDLOCK, ROWLOCK) WHERE RewardID = ? AND IsActive = 1", (reward_id,)); reward_info = cursor.fetchone()
        if not reward_info: message = "Phần thưởng không tồn tại hoặc không hoạt động."; raise Exception(message)
        point_cost, stock, reward_name = reward_info.PointCost, reward_info.Stock, reward_info.Name
        cursor.execute("SELECT PointsBalance FROM Users WITH (UPDLOCK, ROWLOCK) WHERE UserID = ?", (user_id,)); user_info = cursor.fetchone()
        if not user_info: message = "Người dùng không tồn tại."; raise Exception(message)
        current_points = user_info.PointsBalance
        if current_points < point_cost: message = f"Không đủ điểm! Bạn cần {point_cost} điểm, đang có {current_points} điểm."; raise Exception(message)
        if stock is not None and stock <= 0: message = "Phần thưởng này đã hết hàng."; raise Exception(message)
        cursor.execute("UPDATE Users SET PointsBalance = PointsBalance - ? WHERE UserID = ?", (point_cost, user_id))
        if stock is not None: cursor.execute("UPDATE Rewards SET Stock = Stock - 1 WHERE RewardID = ?", (reward_id,))
        cursor.execute("INSERT INTO PointTransactions (UserID, TransactionType, PointsChange, RelatedRewardID, Notes) VALUES (?, 'redeem_reward', ?, ?, ?)", (user_id, -point_cost, reward_id, f"Redeemed: {reward_name}"))
        conn.commit(); success = True; message = f"Đổi phần thưởng '{reward_name}' thành công!"
    except Exception as e: message = str(e) if not message or message == "Lỗi không xác định." else message; print(f"!!! Lỗi DB/Logic khi đổi thưởng (user {user_id}, reward {reward_id}): {e}"); conn.rollback()
    finally: conn.close()
    return success, message
def evaluate_predictions():
    # ... (Implementation from previous code) ...
    print("--- [Prediction Evaluation] Starting ---"); conn = get_db_conn(); evaluated_count = 0; errors = 0
    if not conn: print("!!! [Prediction Evaluation] No DB connection."); return
    try:
        cursor_fetch = conn.cursor()
        query = "SELECT p.PredictionID, p.UserID, p.MatchID, p.PredictedHomeScore, p.PredictedAwayScore, m.HomeScore AS ActualHomeScore, m.AwayScore AS ActualAwayScore FROM Predictions p JOIN Matches m ON p.MatchID = m.MatchID WHERE p.IsEvaluated = 0 AND m.Status = 'Finished' AND m.HomeScore IS NOT NULL AND m.AwayScore IS NOT NULL;"
        cursor_fetch.execute(query); predictions_to_evaluate = rows_to_dict_list(cursor_fetch); cursor_fetch.close()
        print(f"--- [Prediction Evaluation] Found {len(predictions_to_evaluate)} predictions to evaluate.")
        if not predictions_to_evaluate: print("--- [Prediction Evaluation] No predictions need evaluation."); conn.close(); return
        for pred in predictions_to_evaluate:
            pred_id = pred['PredictionID']; user_id = pred['UserID']; match_id = pred['MatchID']; points_awarded = 0
            try:
                if (pred['PredictedHomeScore'] == pred['ActualHomeScore'] and pred['PredictedAwayScore'] == pred['ActualAwayScore']): points_awarded = POINTS_FOR_EXACT_SCORE
                conn.autocommit = False; cursor_update = conn.cursor()
                cursor_update.execute("UPDATE Predictions SET PointsAwarded = ?, IsEvaluated = 1 WHERE PredictionID = ?", (points_awarded, pred_id))
                if points_awarded > 0:
                    cursor_update.execute("UPDATE Users SET PointsBalance = PointsBalance + ? WHERE UserID = ?", (points_awarded, user_id))
                    cursor_update.execute("INSERT INTO PointTransactions (UserID, TransactionType, PointsChange, RelatedPredictionID, Notes) VALUES (?, 'earn_prediction', ?, ?, ?)", (user_id, points_awarded, pred_id, f"Exact score prediction for match {match_id}"))
                conn.commit(); cursor_update.close(); evaluated_count += 1; print(f"--- [Prediction Evaluation] Evaluated PredictionID {pred_id} for UserID {user_id}. Points: {points_awarded}")
            except Exception as eval_err: errors += 1; print(f"!!! [Prediction Evaluation] Error evaluating PredictionID {pred_id}: {eval_err}"); conn.rollback();
    except Exception as e: print(f"!!! [Prediction Evaluation] General error: {e}")
    finally: conn.close(); print(f"--- [Prediction Evaluation] Finished. Evaluated: {evaluated_count}, Errors: {errors} ---")


# --- SCRIPT EXECUTION & SCHEDULER ---
# ... (execute_sql_update_script, execute_python_update_script, run_periodic_updates) ...
# ... (scheduler setup and atexit register) ...
# (Keep the full implementations of these as previously provided)
def execute_sql_update_script():
    # ... (Implementation) ...
    script_path = UPDATE_SCRIPT_PATH_SQL; print(f"--- [SQL Update] Attempting: {script_path} ---")
    if not os.path.exists(script_path): error_msg = f"SQL script not found: {script_path}"; print(f"!!! [SQL Update] ERROR: {error_msg}"); return False, error_msg
    command = [SQLCMD_PATH, "-S", DB_SERVER, "-d", DB_DATABASE, "-E", "-i", script_path, "-b"]; print(f"--- [SQL Update] Executing: {' '.join(command)} ---")
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=120, encoding='utf-8', errors='replace')
        success_msg = "[SQL Update] OK."; output = f"stdout:\n{result.stdout.strip()}\nstderr:\n{result.stderr.strip()}"; print(f"--- {success_msg} --- \n{output}"); return True, f"{success_msg}\n{output}"
    except FileNotFoundError: error_msg = f"Command '{SQLCMD_PATH}' not found."; print(f"!!! [SQL Update] ERROR: {error_msg}"); return False, error_msg
    except subprocess.CalledProcessError as e: error_msg = f"SQL script failed (Code {e.returncode})."; error_details = f"stdout:\n{e.stdout.strip()}\nstderr:\n{e.stderr.strip()}"; print(f"!!! [SQL Update] ERROR: {error_msg}\n{error_details}"); return False, f"{error_msg}\n{error_details}"
    except subprocess.TimeoutExpired as e: error_msg = f"SQL script timed out ({e.timeout}s)."; timeout_details = f"stdout:\n{e.stdout.strip() if e.stdout else 'N/A'}\nstderr:\n{e.stderr.strip() if e.stderr else 'N/A'}"; print(f"!!! [SQL Update] ERROR: {error_msg}\n{timeout_details}"); return False, f"{error_msg}\n{timeout_details}"
    except Exception as e: error_msg = f"Unexpected error running sqlcmd: {str(e)}"; print(f"!!! [SQL Update] ERROR: {error_msg}"); return False, error_msg
def execute_python_update_script():
    # ... (Implementation) ...
    script_path = UPDATE_SCRIPT_PATH_PYTHON; print(f"--- [Python Update] Attempting: {script_path} ---")
    if not os.path.exists(script_path): error_msg = f"Python script not found: {script_path}"; print(f"!!! [Python Update] ERROR: {error_msg}"); return False, error_msg
    python_executable = sys.executable; command = [python_executable, script_path]; print(f"--- [Python Update] Executing: {' '.join(command)} ---"); print(f"--- [Python Update] Interpreter: {python_executable} ---")
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=180, encoding='utf-8', errors='replace', cwd=APP_DIR)
        success_msg = "[Python Update] OK."; script_output = f"stdout:\n{result.stdout.strip()}\nstderr:\n{result.stderr.strip()}"; print(f"--- {success_msg} --- \n{script_output}"); return True, f"{success_msg}\n{script_output}"
    except FileNotFoundError: error_msg = f"Python interpreter '{python_executable}' or script '{script_path}' not found."; print(f"!!! [Python Update] ERROR: {error_msg}"); return False, error_msg
    except subprocess.CalledProcessError as e: error_msg = f"Python script failed (Code {e.returncode})."; error_details = f"stdout:\n{e.stdout.strip()}\nstderr:\n{e.stderr.strip()}"; print(f"!!! [Python Update] ERROR: {error_msg}\n{error_details}"); return False, f"{error_msg}\n{error_details}"
    except subprocess.TimeoutExpired as e: error_msg = f"Python script timed out ({e.timeout}s)."; timeout_details = f"stdout:\n{e.stdout.strip() if e.stdout else 'N/A'}\nstderr:\n{e.stderr.strip() if e.stderr else 'N/A'}"; print(f"!!! [Python Update] ERROR: {error_msg}\n{timeout_details}"); return False, f"{error_msg}\n{timeout_details}"
    except Exception as e: error_msg = f"Unexpected error running Python script: {str(e)}"; print(f"!!! [Python Update] ERROR: {error_msg}"); return False, error_msg
def run_periodic_updates():
    start_time = time.time(); print("-" * 50); print(f"SCHEDULER: Running @ {datetime.now(VIETNAM_TZ):%Y-%m-%d %H:%M:%S %Z}...");
    print("SCHEDULER: Starting Python script..."); py_success, _ = execute_python_update_script()
    if not py_success: print("SCHEDULER: Python script failed. Aborting update cycle."); print("-" * 50); return
    print("\nSCHEDULER: Python OK. Starting SQL script..."); sql_success, _ = execute_sql_update_script()
    if not sql_success: print("SCHEDULER: SQL script failed. Continuing to evaluation...")
    print("\nSCHEDULER: SQL OK (or skipped). Starting Prediction Evaluation..."); evaluate_predictions()
    duration = time.time() - start_time; print(f"\nSCHEDULER: Finished @ {datetime.now(VIETNAM_TZ):%Y-%m-%d %H:%M:%S %Z}. Duration: {duration:.2f}s."); print("-" * 50)
scheduler = BackgroundScheduler(daemon=True, timezone=str(VIETNAM_TZ))
scheduler.add_job(func=run_periodic_updates, trigger='interval', minutes=UPDATE_INTERVAL_MINUTES, id='periodic_update_job', name=f'Run updates/eval every {UPDATE_INTERVAL_MINUTES} min', replace_existing=True, max_instances=1, misfire_grace_time=30)
def shutdown_scheduler(): print("--- Shutting down scheduler ---"); scheduler.shutdown() if scheduler.running else None; print("--- Scheduler shut down ---")
atexit.register(shutdown_scheduler)


# --- NEW: ADMIN REQUIRED DECORATOR ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not getattr(current_user, 'is_admin', False): # Safely check is_admin
            flash('Bạn không có quyền truy cập vào khu vực quản trị.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- NEW: ADMIN HELPER FUNCTIONS ---
def get_all_users_data():
    conn = get_db_conn(); users_list = []
    if conn:
        try:
            with conn.cursor() as cursor:
                query = "SELECT UserID, Username, Email, PointsBalance, CreatedAt, is_admin FROM Users ORDER BY UserID ASC;"
                cursor.execute(query); users_list = rows_to_dict_list(cursor)
        except Exception as e: print(f"!!! Lỗi khi lấy danh sách tất cả users (admin): {e}")
        finally: conn.close()
    return users_list
def get_all_predictions_data():
    conn = get_db_conn(); predictions_list = []
    if conn:
        try:
            with conn.cursor() as cursor:
                query = """SELECT p.PredictionID, p.UserID, u.Username, p.MatchID, ht.TeamName AS HomeTeamName, aw.TeamName AS AwayTeamName, p.PredictedHomeScore, p.PredictedAwayScore, m.HomeScore AS ActualHomeScore, m.AwayScore AS ActualAwayScore, p.PredictionTime, p.PointsAwarded, p.IsEvaluated, m.Status AS MatchStatus FROM Predictions p JOIN Users u ON p.UserID = u.UserID JOIN Matches m ON p.MatchID = m.MatchID LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID ORDER BY p.PredictionID DESC;"""
                cursor.execute(query); predictions_list_raw = rows_to_dict_list(cursor)
            for pred in predictions_list_raw: pred['PredictionTime'] = convert_to_vietnam_time(pred.get('PredictionTime'))
            predictions_list = predictions_list_raw
        except Exception as e: print(f"!!! Lỗi khi lấy danh sách tất cả predictions (admin): {e}")
        finally: conn.close()
    return predictions_list

# --- NEW: ADMIN BLUEPRINT ---
admin_bp = Blueprint('admin', __name__, url_prefix='/admin', template_folder='templates/admin')

@admin_bp.route('/')
@login_required
@admin_required
def dashboard():
    return render_template('dashboard.html', title='Admin Dashboard')

@admin_bp.route('/users')
@login_required
@admin_required
def view_users():
    all_users = get_all_users_data()
    return render_template('view_users.html', title='View Users', users=all_users)

@admin_bp.route('/predictions')
@login_required
@admin_required
def view_predictions():
    all_predictions = get_all_predictions_data()
    return render_template('view_predictions.html', title='View Predictions', predictions=all_predictions)

# --- REGISTER BLUEPRINT ---
app.register_blueprint(admin_bp)

# --- API ENDPOINTS ---
# ... (fixture_details_api definition remains the same) ...
@app.route('/api/fixture-details')
def fixture_details_api():
    # ...(Implementation - kept for brevity)...
    team1_id = request.args.get('team1_id', type=int); team2_id = request.args.get('team2_id', type=int); stage = request.args.get('stage')
    if not all([team1_id, team2_id, stage]): return jsonify({"error": "Missing required parameters"}), 400
    conn = get_db_conn(); legs_data_final = []
    if conn:
        try:
            with conn.cursor() as cursor:
                 query = "SELECT m.*, ht.TeamName AS HomeTeamName, ht.Crest AS HomeTeamCrest, aw.TeamName AS AwayTeamName, aw.Crest AS AwayTeamCrest FROM Matches m LEFT JOIN Teams ht ON m.HomeTeamID = ht.TeamID LEFT JOIN Teams aw ON m.AwayTeamID = aw.TeamID WHERE m.Stage = ? AND ((m.HomeTeamID = ? AND m.AwayTeamID = ?) OR (m.HomeTeamID = ? AND m.AwayTeamID = ?)) ORDER BY m.MatchDateTime ASC;"
                 cursor.execute(query, (stage, team1_id, team2_id, team2_id, team1_id)); legs_data_raw = rows_to_dict_list(cursor)
            default_crest_path = 'images/default_crest.png'
            for leg in legs_data_raw:
                 vietnam_dt = convert_to_vietnam_time(leg.get('MatchDateTime')); leg['MatchDateTimeStr'] = vietnam_dt.strftime('%d/%m/%Y %H:%M') if vietnam_dt else 'N/A'
                 leg['HomeTeamName'] = leg.get('HomeTeamName', "TBD"); leg['AwayTeamName'] = leg.get('AwayTeamName', "TBD")
                 leg['HomeTeamCrest'] = leg.get('HomeTeamCrest') or default_crest_path; leg['AwayTeamCrest'] = leg.get('AwayTeamCrest') or default_crest_path
                 legs_data_final.append(leg)
        except pyodbc.Error as db_err: print(f"!!! Lỗi API DB: {db_err}"); return jsonify({"error": f"DB error: {db_err}"}), 500
        except Exception as e: print(f"!!! Lỗi API: {e}"); return jsonify({"error": f"API error: {e}"}), 500
        finally: conn.close()
    else: return jsonify({"error": "DB connection failed"}), 503
    return jsonify(legs_data_final)


# <<< UPDATE: Protect trigger update API with admin_required >>>
@app.route('/api/admin/trigger-update', methods=['POST'])
@login_required
@admin_required # <<< USE NEW DECORATOR
def trigger_manual_update_api():
    print("--- API: Received manual trigger update request (ADMIN) ---")
    try:
        run_periodic_updates()
        return jsonify({"success": True, "message": "Manual update process triggered successfully."}), 200
    except Exception as e:
         print(f"--- API: Error during manual trigger: {e} ---")
         return jsonify({"success": False, "message": f"Error during update: {e}"}), 500

# === AUTHENTICATION ROUTES ===
# ... (register, login, logout routes remain the same) ...
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated: return redirect(url_for('index'))
    form = RegistrationForm()
    if form.validate_on_submit():
        new_user = add_db_user(form.username.data, form.email.data, form.password.data)
        if new_user:
            flash(f'Tạo tài khoản thành công cho {form.username.data}! Bạn có thể đăng nhập ngay.', 'success')
            return redirect(url_for('login'))
        else:
             if not form.username.errors and not form.email.errors: flash('Đã xảy ra lỗi không xác định trong quá trình đăng ký.', 'danger')
    return render_template('register.html', title='Đăng ký', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated: return redirect(url_for('index'))
    form = LoginForm()
    if form.validate_on_submit():
        user = find_user_by_username(form.username.data)
        # <<< Use check_password_hash directly >>>
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user, remember=form.remember_me.data)
            flash('Đăng nhập thành công!', 'success')
            next_page = request.args.get('next')
            if next_page and not next_page.startswith('/'): next_page = None
            return redirect(next_page or url_for('index'))
        else:
            flash('Tên đăng nhập hoặc mật khẩu không đúng.', 'danger')
    return render_template('login.html', title='Đăng nhập', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user(); flash('Bạn đã đăng xuất.', 'info'); return redirect(url_for('index'))


# === APPLICATION ROUTES ===
# ... (index, league_stage_view, team_matches_view, knockout_stage_view) ...
# ... (predict_view, submit_prediction, exchange_view, redeem_view) ...
# (Keep the implementations the same as the previous correct version)
@app.route('/')
def index():
    user_points = current_user.points_balance if current_user.is_authenticated else 0
    scheduled_matches = get_scheduled_matches_data()
    return render_template('index.html', scheduled_matches=scheduled_matches, user_points=user_points, current_user=current_user)

@app.route('/league-stage')
def league_stage_view():
    standings = get_standings_data()
    user_points = current_user.points_balance if current_user.is_authenticated else 0
    return render_template('league_stage.html', standings=standings, user_points=user_points, current_user=current_user)

@app.route('/team/<int:team_id>/matches')
def team_matches_view(team_id):
    team_info = get_team_data(team_id)
    if not team_info: abort(404, description=f"Không tìm thấy đội với ID {team_id}")
    matches = get_matches_for_team(team_id)
    user_points = current_user.points_balance if current_user.is_authenticated else 0
    return render_template('team_matches.html', team=team_info, matches=matches, user_points=user_points, current_user=current_user)

@app.route('/knockout-stage')
def knockout_stage_view():
    structured_data = get_structured_knockout_data()
    user_points = current_user.points_balance if current_user.is_authenticated else 0
    return render_template('knockout_stage.html', grouped_pairings=structured_data, stage_order=KNOCKOUT_STAGES_ORDER, user_points=user_points, current_user=current_user)

@app.route('/predict', methods=['GET'])
@login_required
def predict_view():
    # --- Debug Print 6 ---
    print(f"--- DEBUG [predict_view]: Entered route. Current User: {current_user.username} (ID: {current_user.id}, Type: {type(current_user.id)}) ---")
    # --------------------
    predictable_matches = get_predictable_matches(current_user.id)
    # --- Debug Print 7 ---
    print(f"--- DEBUG [predict_view]: Calling get_user_predictions for UserID: {current_user.id} ---")
    # --------------------
    user_predictions = get_user_predictions(current_user.id)
    # --- Debug Print 8 ---
    print(f"--- DEBUG [predict_view]: get_user_predictions returned {len(user_predictions)} predictions ---")
    # --------------------
    user_points = current_user.points_balance
    forms = {}
    for match in predictable_matches: forms[match['MatchID']] = PredictionForm(prefix=f"match-{match['MatchID']}-")
    return render_template('predict.html', matches=predictable_matches, predictions=user_predictions, user_points=user_points, current_user=current_user, forms=forms)

@app.route('/predict/submit/<int:match_id>', methods=['POST'])
@login_required
def submit_prediction(match_id):
    form = PredictionForm(prefix=f"match-{match_id}-")
    if form.validate_on_submit():
        home_score = form.home_score.data; away_score = form.away_score.data
        success, message = add_prediction(current_user.id, match_id, home_score, away_score)
        flash(message, 'success' if success else 'danger')
    else:
        for field, errors in form.errors.items():
            label = getattr(getattr(form, field), 'label', None); field_name = label.text if label else field.replace('_', ' ').title()
            for error in errors: flash(f"Lỗi ở ô {field_name}: {error}", 'danger')
    return redirect(url_for('predict_view'))

@app.route('/exchange', methods=['GET'])
@login_required
def exchange_view():
    rewards = get_active_rewards()
    user_points = current_user.points_balance
    return render_template('exchange.html', rewards=rewards, user_points=user_points, current_user=current_user)

@app.route('/exchange/redeem/<int:reward_id>', methods=['POST'])
@login_required
def redeem_view(reward_id):
    user_to_redeem = load_user(current_user.id) # Reload for fresh points
    if not user_to_redeem: flash("Lỗi: Không thể tải thông tin người dùng.", "danger"); return redirect(url_for('exchange_view'))
    success, message = redeem_reward(user_to_redeem.id, reward_id)
    if success:
        flash(message, 'success')
        final_user = load_user(user_to_redeem.id) # Reload after successful redeem
        if final_user: login_user(final_user, remember=current_user.is_remembered) # Re-login to update session
        else: logout_user(); flash("Đã xảy ra lỗi cập nhật điểm.", "warning"); return redirect(url_for('login'))
    else: flash(message, 'danger')
    return redirect(url_for('exchange_view'))


# --- CHẠY FLASK APP ---
if __name__ == '__main__':
    # ... (Startup logic remains the same) ...
    print("-" * 30); print("RUNNING STARTUP DATA UPDATE..."); print("(This might take a moment)"); print("-" * 30)
    try: run_periodic_updates()
    except Exception as startup_err: print(f"!!! FATAL ERROR during startup update: {startup_err} !!!")
    print("-" * 30)
    if not app.debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        try: print("--- Attempting to start Background Scheduler ---"); scheduler.start(); print(f"--- Background Scheduler Started (Interval: {UPDATE_INTERVAL_MINUTES} min) ---")
        except (KeyboardInterrupt, SystemExit): print("\n!!! Scheduler start interrupted. Shutting down. !!!"); shutdown_scheduler()
        except Exception as sched_err: print(f"!!! Error starting scheduler: {sched_err} !!!")
    else: print("--- Scheduler not started in parent reloader process ---")
    print("-" * 30); print(f"STARTING FLASK SERVER (Debug: {app.debug})..."); print(f"Access at: http://localhost:5000 or http://<your-ip>:5000"); print("-" * 30)
    app.run(debug=True, host='0.0.0.0', port=5000) # Port 5000 is default