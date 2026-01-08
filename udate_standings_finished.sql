use ChampionsLeague

-- Xóa trigger cũ nếu tồn tại
IF OBJECT_ID('UpdateStandings_AfterInsertOrUpdate', 'TR') IS NOT NULL
    DROP TRIGGER UpdateStandings_AfterInsertOrUpdate;
GO
IF OBJECT_ID('UpdateStandings_AfterMatch', 'TR') IS NOT NULL -- Xóa cả tên trigger cũ nếu còn
    DROP TRIGGER UpdateStandings_AfterMatch;
GO

PRINT N'Tạo Trigger UpdateStandings_AfterInsertOrUpdate (Sửa lỗi Parsing Lần 2)...';
GO

CREATE TRIGGER UpdateStandings_AfterInsertOrUpdate
ON Matches
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    PRINT '--- Trigger UpdateStandings_AfterInsertOrUpdate KÍCH HOẠT ---';
	DECLARE @TargetStages TABLE (StageName NVARCHAR(50));
    DECLARE @TargetStage NVARCHAR(50) = 'LEAGUE_STAGE'; -- <<<<<<< SỬA TÊN STAGE NẾU CẦN
	INSERT INTO @TargetStages VALUES ('LEAGUE_STAGE');
    PRINT CONCAT('>>> Mục tiêu Stage: ''', @TargetStage, '''');

    -- Bước 1: Tạo bảng tạm chứa các trận đấu có khả năng cần xử lý
    SELECT
        i.MatchID, i.HomeTeamID, i.AwayTeamID, i.HomeScore, i.AwayScore
    INTO #MatchesToProcess
    FROM inserted i
    WHERE
        i.Status = 'Finished'
        AND i.Stage = @TargetStage
        AND i.HomeScore IS NOT NULL
        AND i.AwayScore IS NOT NULL
        AND NOT EXISTS (
               SELECT 1 FROM deleted d WHERE d.MatchID = i.MatchID AND d.Status = 'Finished'
            );

    -- Bước 2: Kiểm tra xem bảng tạm có dữ liệu không
    IF EXISTS (SELECT 1 FROM #MatchesToProcess)
    BEGIN
        -- *** SỬA LỖI Msg 1046 TẠI ĐÂY ***
        -- Khai báo và tính COUNT(*) vào biến *bên trong* khối IF
        DECLARE @MatchCount INT;
        SELECT @MatchCount = COUNT(*) FROM #MatchesToProcess;

        PRINT CONCAT('>>> Tìm thấy ', @MatchCount, ' trận đấu cần cập nhật Standings.'); -- Sử dụng biến
        PRINT '>>> Danh sách MatchID cần xử lý:';
        SELECT MatchID FROM #MatchesToProcess;

        BEGIN TRY
            PRINT '    -> Bắt đầu khối TRY để cập nhật Standings...';

            -- 1. Cập nhật số trận đã đấu
            UPDATE s
            SET MatchesPlayed = s.MatchesPlayed + 1
            FROM Standings s
            INNER JOIN #MatchesToProcess mp ON s.TeamID IN (mp.HomeTeamID, mp.AwayTeamID);
            PRINT CONCAT('    -> Đã cập nhật MatchesPlayed cho ', @@ROWCOUNT, ' đội.');

            -- 2. Cập nhật Thắng/Hòa/Thua và Điểm
            UPDATE s
            SET
                Wins = s.Wins + CASE WHEN s.TeamID = mp.HomeTeamID AND mp.HomeScore > mp.AwayScore THEN 1 WHEN s.TeamID = mp.AwayTeamID AND mp.AwayScore > mp.HomeScore THEN 1 ELSE 0 END,
                Draws = s.Draws + CASE WHEN mp.HomeScore = mp.AwayScore THEN 1 ELSE 0 END,
                Losses = s.Losses + CASE WHEN s.TeamID = mp.HomeTeamID AND mp.HomeScore < mp.AwayScore THEN 1 WHEN s.TeamID = mp.AwayTeamID AND mp.AwayScore < mp.HomeScore THEN 1 ELSE 0 END,
                Points = s.Points + CASE WHEN s.TeamID = mp.HomeTeamID AND mp.HomeScore > mp.AwayScore THEN 3 WHEN s.TeamID = mp.AwayTeamID AND mp.AwayScore > mp.HomeScore THEN 3 WHEN mp.HomeScore = mp.AwayScore THEN 1 ELSE 0 END
            FROM Standings s
            INNER JOIN #MatchesToProcess mp ON s.TeamID IN (mp.HomeTeamID, mp.AwayTeamID);
            PRINT CONCAT('    -> Đã cập nhật W/D/L/Pts cho ', @@ROWCOUNT, ' dòng standings.');

            -- 3. Cập nhật Bàn thắng / Bàn thua
            UPDATE s
            SET
                GoalsFor = s.GoalsFor + CASE WHEN s.TeamID = mp.HomeTeamID THEN mp.HomeScore WHEN s.TeamID = mp.AwayTeamID THEN mp.AwayScore ELSE 0 END,
                GoalsAgainst = s.GoalsAgainst + CASE WHEN s.TeamID = mp.HomeTeamID THEN mp.AwayScore WHEN s.TeamID = mp.AwayTeamID THEN mp.HomeScore ELSE 0 END
            FROM Standings s
            INNER JOIN #MatchesToProcess mp ON s.TeamID IN (mp.HomeTeamID, mp.AwayTeamID);
            PRINT CONCAT('    -> Đã cập nhật GF/GA cho ', @@ROWCOUNT, ' dòng standings.');

            PRINT '    -> Trigger: Cập nhật Standings trong TRY hoàn tất.';

        END TRY
        BEGIN CATCH
            PRINT 'XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX';
            PRINT 'XXX LỖI NGHIÊM TRỌNG trong Trigger UpdateStandings_AfterInsertOrUpdate! XXX';
            PRINT CONCAT(' - Số lỗi: ', ERROR_NUMBER());
            PRINT CONCAT(' - Trạng thái lỗi: ', ERROR_STATE());
            PRINT CONCAT(' - Mức độ nghiêm trọng: ', ERROR_SEVERITY());
            PRINT CONCAT(' - Dòng lỗi: ', ERROR_LINE());
            PRINT CONCAT(' - Thủ tục/Trigger lỗi: ', ISNULL(ERROR_PROCEDURE(), 'N/A'));
            PRINT CONCAT(' - Thông báo lỗi: ', ERROR_MESSAGE());
            PRINT 'XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX';
        END CATCH
    END
    ELSE
    BEGIN
        PRINT '>>> Không tìm thấy trận đấu nào mới kết thúc hoặc được thêm vào ở trạng thái Finished cần xử lý.';
    END

    -- Bước 3: Luôn dọn dẹp bảng tạm ở cuối
    IF OBJECT_ID('tempdb..#MatchesToProcess') IS NOT NULL
    BEGIN
        DROP TABLE #MatchesToProcess;
        PRINT '    -> Đã xóa bảng tạm #MatchesToProcess.';
    END

    PRINT '--- Trigger UpdateStandings_AfterInsertOrUpdate KẾT THÚC ---';
    PRINT '';
END;
GO

PRINT N'Trigger UpdateStandings_AfterInsertOrUpdate đã được tạo/cập nhật.';
GO

-- Đảm bảo trigger được kích hoạt
ALTER TABLE Matches ENABLE TRIGGER UpdateStandings_AfterInsertOrUpdate;
GO
PRINT N'Trigger đã được ENABLE.';
GO