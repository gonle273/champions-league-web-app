USE ChampionsLeague;
GO

PRINT 'Setting CORRECT relative ImagePaths in Rewards table...';

-- Update using RELATIVE paths and ensuring .png extension
UPDATE Rewards
SET ImagePath = 'images/rewards/mobifone_100k.png'
WHERE Name LIKE '%100k Phone Card%'; -- Adjust LIKE if name changed

UPDATE Rewards
SET ImagePath = 'images/rewards/spotify_premium.png'
WHERE Name LIKE '%Spotify Premium Subscription (6 Months)%'; -- Adjust LIKE if name changed

UPDATE Rewards
SET ImagePath = 'images/rewards/netflix_premium.png'
WHERE Name LIKE '%Netflix Premium Subscription (3 Months)%'; -- Adjust LIKE if name changed

UPDATE Rewards
SET ImagePath = 'images/rewards/uel_ball.png'
WHERE Name LIKE '%UEL 24/25 Kipsta Official Match Football%'; -- Adjust LIKE if name changed

UPDATE Rewards
SET ImagePath = 'images/rewards/ucl_ball.png'
WHERE Name LIKE '%UCL Pro 24/25 Knockout Phase Ball%'; -- Adjust LIKE if name changed

GO

PRINT 'ImagePaths updated with relative paths. Verify below:';
GO

-- Verify the changes
SELECT RewardID, Name, ImagePath FROM Rewards;
GO