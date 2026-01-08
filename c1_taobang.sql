-- Bảng Đội bóng
USE ChampionsLeague;

CREATE TABLE Teams (
    TeamID INT PRIMARY KEY,
    TeamName NVARCHAR(100) NOT NULL,
    Country NVARCHAR(50) NULL,
    FoundedYear INT NULL,
    Crest NVARCHAR(255) NULL
);
PRINT ' -> Đã tạo bảng Teams.';
GO

-- Bảng Cầu thủ
CREATE TABLE Players (
    PlayerID INT IDENTITY(1,1) PRIMARY KEY,
    PlayerName NVARCHAR(255) NOT NULL,
    TeamID INT NOT NULL,
    Position NVARCHAR(50) NULL,
    FOREIGN KEY (TeamID) REFERENCES Teams(TeamID) ON DELETE CASCADE
);
PRINT ' -> Đã tạo bảng Players.';
GO

-- Bảng Trận đấu
CREATE TABLE Matches (
    MatchID INT PRIMARY KEY,
    MatchDateTime DATETIME2(0) NOT NULL,
    HomeTeamID INT NULL,
    AwayTeamID INT NULL,
    HomeScore INT NULL,
    AwayScore INT NULL,
	Stage NVARCHAR(50) NULL,
    Stadium NVARCHAR(100) NULL,
    Status NVARCHAR(20) NOT NULL CHECK (Status IN ('Scheduled', 'Live', 'Finished')),
    LastUpdated DATETIME2(0) DEFAULT GETUTCDATE(),
    FOREIGN KEY (HomeTeamID) REFERENCES Teams(TeamID),
    FOREIGN KEY (AwayTeamID) REFERENCES Teams(TeamID)
);
PRINT ' -> Đã tạo bảng Matches.';
GO

-- Bảng Tham gia trận đấu
CREATE TABLE Participations (
    ParticipationID INT IDENTITY(1,1) PRIMARY KEY,
    PlayerID INT NOT NULL,
    MatchID INT NOT NULL,
    FOREIGN KEY (PlayerID) REFERENCES Players(PlayerID) ON DELETE CASCADE,
    FOREIGN KEY (MatchID) REFERENCES Matches(MatchID) ON DELETE CASCADE
);
PRINT ' -> Đã tạo bảng Participations.';
GO

-- Bảng Sự kiện trận đấu
CREATE TABLE MatchEvents (
    EventID INT IDENTITY(1,1) PRIMARY KEY,
    MatchID INT NOT NULL,
    PlayerID INT NULL,
    EventType NVARCHAR(50) NOT NULL,
    EventTime INT NULL,
    FOREIGN KEY (MatchID) REFERENCES Matches(MatchID) ON DELETE CASCADE,
    FOREIGN KEY (PlayerID) REFERENCES Players(PlayerID)
);
PRINT ' -> Đã tạo bảng MatchEvents.';
GO

-- Bảng Cập nhật Live (Lịch sử)
CREATE TABLE LiveUpdates (
    UpdateID INT IDENTITY(1,1) PRIMARY KEY,
    MatchID INT NOT NULL,
    UpdateTime DATETIME2(0) DEFAULT GETUTCDATE(),
    HomeScore INT NULL,
    AwayScore INT NULL,
    Status NVARCHAR(20) NULL,
    FOREIGN KEY (MatchID) REFERENCES Matches(MatchID) ON DELETE CASCADE
);
PRINT ' -> Đã tạo bảng LiveUpdates.';
GO

-- Bảng Xếp hạng
CREATE TABLE Standings (
    TeamID INT PRIMARY KEY,
    MatchesPlayed INT DEFAULT 0 NOT NULL,
    Wins INT DEFAULT 0 NOT NULL,
    Draws INT DEFAULT 0 NOT NULL,
    Losses INT DEFAULT 0 NOT NULL,
    Points INT DEFAULT 0 NOT NULL,
    GoalsFor INT DEFAULT 0 NOT NULL,
    GoalsAgainst INT DEFAULT 0 NOT NULL,
    GoalDifference AS (GoalsFor - GoalsAgainst),
    FOREIGN KEY (TeamID) REFERENCES Teams(TeamID) ON DELETE CASCADE
);
    INSERT INTO Standings (TeamID)
    SELECT TeamID FROM Teams;
PRINT ' -> Đã tạo bảng Standings.';
GO

-- Bảng Xếp hạng Vua phá lưới
CREATE TABLE TopScorers (
    ScorerRankID INT IDENTITY(1,1) PRIMARY KEY,
    PlayerID INT NOT NULL,
    TeamID INT NOT NULL,
    Goals INT NOT NULL DEFAULT 0,
    Assists INT NULL DEFAULT 0,
    PlayedMatches INT NULL,
    LastUpdated DATETIME2(0) DEFAULT GETUTCDATE(),
    FOREIGN KEY (PlayerID) REFERENCES Players(PlayerID) ON DELETE CASCADE,
    FOREIGN KEY (TeamID) REFERENCES Teams(TeamID) ON DELETE NO ACTION,
    CONSTRAINT UQ_TopScorers_Player UNIQUE (PlayerID)
);
PRINT ' -> Đã tạo bảng TopScorers.';
GO

-- 1. Users Table (Basic Example - NEEDS PROPER AUTHENTICATION IN A REAL APP)
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'Users')
BEGIN
    CREATE TABLE Users (
        UserID INT IDENTITY(1,1) PRIMARY KEY,
        Username NVARCHAR(50) NOT NULL UNIQUE,
        PasswordHash NVARCHAR(255) NOT NULL, -- Store HASHED passwords, not plain text!
        Email NVARCHAR(100) UNIQUE,
        PointsBalance INT NOT NULL DEFAULT 0,
        CreatedAt DATETIME2 DEFAULT GETUTCDATE(),
        is_admin BIT NOT NULL DEFAULT 0 -- BIT is SQL Server's boolean, default to non-admin
    );
    PRINT 'Users table created.';
    -- Add a dummy user for testing (replace with actual registration later)
    -- IMPORTANT: Use a proper hashing library in Python (like Werkzeug or passlib) to generate the hash
    INSERT INTO Users (Username, PasswordHash, Email, PointsBalance, is_admin) VALUES ('Admin', '111108Balls@', 'ben1@gmail.com', 100, 1);
    PRINT 'Admin user inserted into Users table.';
END
ELSE
BEGIN
    -- If Users table exists, ensure it has PointsBalance column
    IF NOT EXISTS (SELECT * FROM sys.columns WHERE Name = N'PointsBalance' AND Object_ID = Object_ID(N'dbo.Users'))
    BEGIN
        ALTER TABLE Users ADD PointsBalance INT NOT NULL DEFAULT 0;
        PRINT 'PointsBalance column added to Users table.';
    END
    ELSE
        PRINT 'Users table already exists, checked for PointsBalance column.';
END
GO

-- 2. Predictions Table
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'Predictions')
BEGIN
    CREATE TABLE Predictions (
        PredictionID INT IDENTITY(1,1) PRIMARY KEY,
        UserID INT NOT NULL,
        MatchID INT NOT NULL,
        PredictedHomeScore INT NOT NULL,
        PredictedAwayScore INT NOT NULL,
        PredictionTime DATETIME2 NOT NULL DEFAULT GETUTCDATE(),
        PointsAwarded INT NULL, -- Points awarded after evaluation (e.g., 3 for exact, 1 for outcome, 0 otherwise)
        IsEvaluated BIT NOT NULL DEFAULT 0, -- Flag to check if prediction has been scored

        CONSTRAINT FK_Predictions_Users FOREIGN KEY (UserID) REFERENCES Users(UserID),
        CONSTRAINT FK_Predictions_Matches FOREIGN KEY (MatchID) REFERENCES Matches(MatchID),
        CONSTRAINT UQ_User_Match_Prediction UNIQUE (UserID, MatchID) -- Ensure one prediction per user per match
    );
    PRINT 'Predictions table created.';
    -- Add index for faster lookups during evaluation
    CREATE INDEX IX_Predictions_MatchID_IsEvaluated ON Predictions(MatchID) WHERE IsEvaluated = 0;
    PRINT 'Index created on Predictions table.';
END
ELSE
    PRINT 'Predictions table already exists.';
GO

-- 3. Rewards Table
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'Rewards')
BEGIN
    CREATE TABLE Rewards (
        RewardID INT IDENTITY(1,1) PRIMARY KEY,
        Name NVARCHAR(100) NOT NULL,
        Description NVARCHAR(500) NULL,
        PointCost INT NOT NULL CHECK (PointCost > 0),
        IsActive BIT NOT NULL DEFAULT 1, -- To enable/disable rewards without deleting
        Stock INT NULL, -- Optional: Limit availability (NULL means unlimited)
        ImagePath NVARCHAR(255) NULL
    );
    PRINT 'Rewards table created.';
    -- Add some sample rewards
    INSERT INTO Rewards (Name, Description, PointCost, IsActive, Stock) VALUES
    ('100k Phone Card', 'Digital code for a 100,000 VND Viettel/Mobifone/Vinaphone phone top-up.', 100, 1, 500),
    ('Spotify Premium Subscription (6 Months)', 'Subscription code for 6 months of Spotify Premium.', 300, 1, 225),
    ('Netflix Premium Subscription (3 Months)', 'Subscription code for 3 months of Netflix Premium.', 600, 1, 100),
	('UEL 24/25 Kipsta Official Match Football', 'Official match ball of the 24/25 UEFA Europa League knockout stages.', 1400, 1, 20),
	('UCL Pro 24/25 Knockout Phase Ball', 'Official match ball of the 24/25 UEFA Champions League knockout stages.', 2750, 1, 10);
    PRINT 'Sample rewards inserted into Rewards table.';
END
ELSE
    PRINT 'Rewards table already exists.';
GO

-- 4. PointTransactions Table
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'PointTransactions')
BEGIN
    CREATE TABLE PointTransactions (
        TransactionID BIGINT IDENTITY(1,1) PRIMARY KEY,
        UserID INT NOT NULL,
        TransactionType VARCHAR(50) NOT NULL, -- e.g., 'earn_prediction', 'redeem_reward', 'manual_adjustment'
        PointsChange INT NOT NULL, -- Positive for earning, negative for spending
        Timestamp DATETIME2 NOT NULL DEFAULT GETUTCDATE(),
        RelatedPredictionID INT NULL, -- Link to the prediction if type is 'earn_prediction'
        RelatedRewardID INT NULL,     -- Link to the reward if type is 'redeem_reward'
        Notes NVARCHAR(255) NULL,

        CONSTRAINT FK_PointTransactions_Users FOREIGN KEY (UserID) REFERENCES Users(UserID),
        CONSTRAINT FK_PointTransactions_Predictions FOREIGN KEY (RelatedPredictionID) REFERENCES Predictions(PredictionID),
        CONSTRAINT FK_PointTransactions_Rewards FOREIGN KEY (RelatedRewardID) REFERENCES Rewards(RewardID),
        CONSTRAINT CK_PointsChange_NotZero CHECK (PointsChange != 0)
    );
    PRINT 'PointTransactions table created.';
    -- Add index for user transaction history lookup
    CREATE INDEX IX_PointTransactions_UserID ON PointTransactions(UserID);
    PRINT 'Index created on PointTransactions table.';
END
ELSE
    PRINT 'PointTransactions table already exists.';
GO