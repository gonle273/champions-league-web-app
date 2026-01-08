use ChampionsLeague

-- Xóa View cũ nếu tồn tại
IF OBJECT_ID('vwLiveStandings', 'V') IS NOT NULL
DROP VIEW vwLiveStandings;
GO
PRINT N'Tạo lại View vwLiveStandings để bao gồm cả Finished W/D/L...';
GO

CREATE VIEW vwLiveStandings AS
WITH BaseStandings AS (
    SELECT s.TeamID, s.MatchesPlayed, s.Wins, s.Draws, s.Losses, s.Points, s.GoalsFor, s.GoalsAgainst
    FROM Standings s
),
LiveMatches AS (
    SELECT MatchID, HomeTeamID, AwayTeamID, ISNULL(HomeScore, 0) AS CurrentHomeScore, ISNULL(AwayScore, 0) AS CurrentAwayScore
    FROM Matches WHERE Status = 'Live' AND Stage = 'LEAGUE_STAGE'
),
LiveTeamAdjustments AS (
    SELECT HomeTeamID AS TeamID, 1 AS LiveMatchesPlayed, CASE WHEN CurrentHomeScore > CurrentAwayScore THEN 3 WHEN CurrentHomeScore = CurrentAwayScore THEN 1 ELSE 0 END AS LivePoints, CurrentHomeScore AS LiveGoalsFor, CurrentAwayScore AS LiveGoalsAgainst FROM LiveMatches
    UNION ALL
    SELECT AwayTeamID AS TeamID, 1 AS LiveMatchesPlayed, CASE WHEN CurrentAwayScore > CurrentHomeScore THEN 3 WHEN CurrentHomeScore = CurrentAwayScore THEN 1 ELSE 0 END AS LivePoints, CurrentAwayScore AS LiveGoalsFor, CurrentHomeScore AS LiveGoalsAgainst FROM LiveMatches
),
AggregatedLiveAdjustments AS (
    SELECT TeamID, SUM(LiveMatchesPlayed) AS TotalLiveMatches, SUM(LivePoints) AS TotalLivePoints, SUM(LiveGoalsFor) AS TotalLiveGoalsFor, SUM(LiveGoalsAgainst) AS TotalLiveGoalsAgainst
    FROM LiveTeamAdjustments GROUP BY TeamID
)
SELECT
    bs.TeamID, t.TeamName,
    bs.MatchesPlayed + ISNULL(ala.TotalLiveMatches, 0) AS LiveMatchesPlayed,
    bs.Points + ISNULL(ala.TotalLivePoints, 0) AS LivePoints,
    bs.GoalsFor + ISNULL(ala.TotalLiveGoalsFor, 0) AS LiveGoalsFor,
    bs.GoalsAgainst + ISNULL(ala.TotalLiveGoalsAgainst, 0) AS LiveGoalsAgainst,
    (bs.GoalsFor + ISNULL(ala.TotalLiveGoalsFor, 0)) - (bs.GoalsAgainst + ISNULL(ala.TotalLiveGoalsAgainst, 0)) AS LiveGoalDifference,
    bs.MatchesPlayed AS FinishedMatchesPlayed, bs.Points AS FinishedPoints, bs.GoalsFor AS FinishedGoalsFor, bs.GoalsAgainst AS FinishedGoalsAgainst, bs.GoalsFor - bs.GoalsAgainst AS FinishedGoalDifference
FROM BaseStandings bs
INNER JOIN Teams t ON bs.TeamID = t.TeamID
LEFT JOIN AggregatedLiveAdjustments ala ON bs.TeamID = ala.TeamID;
GO
PRINT N' -> View vwLiveStandings đã được tạo.';
GO
