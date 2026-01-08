UPDATE Standings
SET MatchesPlayed = MatchesPlayed - 1
WHERE TeamID IN (SELECT HomeTeamID FROM Matches WHERE Status = 'Finished');
