    CREATE TABLE Standings (
        TeamID INT PRIMARY KEY,
        MatchesPlayed INT DEFAULT 0,
        Wins INT DEFAULT 0,
        Draws INT DEFAULT 0,
        Losses INT DEFAULT 0,
        Points INT DEFAULT 0,
        GoalsFor INT DEFAULT 0,
        GoalsAgainst INT DEFAULT 0,
        GoalDifference INT DEFAULT 0,
        FOREIGN KEY (TeamID) REFERENCES Teams(TeamID) ON DELETE CASCADE
    );

    INSERT INTO Standings (TeamID)
    SELECT TeamID FROM Teams;


