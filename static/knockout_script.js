// static/knockout_script.js
document.addEventListener('DOMContentLoaded', () => {
    
    console.log("Knockout DOM loaded. Initializing script...");

    // --- Lấy các phần tử quan trọng ---
    const knockoutContainer = document.getElementById('contentArea');
    let tooltipElement = document.getElementById('click-tooltip');

    // Log xem các phần tử có được tìm thấy không
    console.log("Knockout Container selected:", knockoutContainer);
    console.log("Initial Tooltip element:", tooltipElement);

    // --- Kiểm tra và Tạo Tooltip (nếu chưa có trong HTML) ---
    if (!tooltipElement) {
        console.warn("--- Tooltip element #click-tooltip not found in HTML. Creating dynamically...");
        tooltipElement = document.createElement('div');
        tooltipElement.id = 'click-tooltip';
        tooltipElement.className = 'click-tooltip'; 
        tooltipElement.style.display = 'none';      
        tooltipElement.style.position = 'absolute'; 
        document.body.appendChild(tooltipElement);
        console.log("--- Tooltip element created dynamically.");
    } else {
        console.log("--- Tooltip element #click-tooltip found in HTML.");
        // Đảm bảo tooltip ẩn khi tải trang
        tooltipElement.classList.remove('visible');
        tooltipElement.style.opacity = '0';
        tooltipElement.style.visibility = 'hidden';
        tooltipElement.style.display = 'none';
    }

    // Biến quản lý timeout ẩn tooltip
    let tooltipTimeout;

    // --- Hàm hiển thị tooltip ---
    function showTooltip(contentHTML, event) {
        console.log("+++ showTooltip called. Event target:", event.target);
        clearTimeout(tooltipTimeout);

        if (!tooltipElement) {
            console.error("!!! FATAL: Tooltip element is null in showTooltip!");
            return; 
        }
        console.log("--- Tooltip element ref in showTooltip:", tooltipElement);

        tooltipElement.innerHTML = contentHTML; // Đặt nội dung HTML

        // --- THAY ĐỔI VỊ TRÍ ---
        const scrollX = window.pageXOffset || document.documentElement.scrollLeft;
        const scrollY = window.pageYOffset || document.documentElement.scrollTop;
        const clickX = event.pageX; // Tọa độ X 
        const clickY = event.pageY; // Tọa độ Y 
        const offsetX = 0;  
        const offsetY = 0;

        // Đặt ẩn tạm thời để đo kích thước chính xác
        tooltipElement.style.opacity = '0';
        tooltipElement.style.visibility = 'hidden';
        tooltipElement.style.display = 'block'; // Phải là block để offsetWidth/Height hoạt động

        //Lấy kích thước thực tế của tooltip sau khi có nội dung
        const tooltipWidth = tooltipElement.offsetWidth;
        const tooltipHeight = tooltipElement.offsetHeight;
        console.log(`--- Measured tooltip dimensions: ${tooltipWidth}x${tooltipHeight}`);

        //tránh bị tràn màn hình
        let finalX = clickX + offsetX; // áp dụng offset (bây giờ là 0)
        let finalY = clickY + offsetY; // áp dụng offset (bây giờ là 0)

        //nếu tràn màn hình
        if (finalX + tooltipWidth > window.innerWidth + scrollX) {
            finalX = clickX - tooltipWidth - offsetX; // Dịch sang trái con trỏ
        }
        if (finalY + tooltipHeight > window.innerHeight + scrollY) {
            finalY = clickY - tooltipHeight - offsetY; // Dịch lên trên con trỏ
        }
        // Đảm bảo không bị ẩn sau rìa trái/trên
        if (finalX < scrollX) { finalX = scrollX + 5; }
        if (finalY < scrollY) { finalY = scrollY + 5; }

        //tooltip hiện ra (qua CSS)
        tooltipElement.style.left = `${finalX}px`;
        tooltipElement.style.top = `${finalY}px`;
        tooltipElement.style.visibility = 'visible';
        tooltipElement.style.opacity = '1';
        tooltipElement.classList.add('visible');

        console.log(`+++ Tooltip applied styles: left=${tooltipElement.style.left}, top=${tooltipElement.style.top}, display=${tooltipElement.style.display}, visibility=${tooltipElement.style.visibility}, opacity=${tooltipElement.style.opacity}`);
        console.log("+++ Tooltip classList:", tooltipElement.classList);
    }

    // --- Hàm ẩn tooltip ---
    function hideTooltip() {
        console.log("--- hideTooltip called");
        clearTimeout(tooltipTimeout); 

        if (tooltipElement) {
            tooltipElement.style.opacity = '0';        
            tooltipElement.style.visibility = 'hidden'; 
            tooltipElement.classList.remove('visible'); 

            // Đặt display: none sau khi transition kết thúc
            tooltipTimeout = setTimeout(() => {
                if (!tooltipElement.classList.contains('visible')) {
                    tooltipElement.style.display = 'none';
                    console.log("--- Tooltip display set to none after timeout.");
                }
            }, 200);
        } else {
            console.warn("--- hideTooltip called but tooltipElement is null.");
        }
    }

    // --- Hàm xử lý click chung cho các Fixture Knockout ---
    function handleFixtureClick(event) {
        console.log(">>> Click detected inside knockoutContainer. Target:", event.target);
        const fixtureElement = event.target.closest('.fixture.knockout-fixture');
        console.log("--- Closest '.fixture.knockout-fixture' found:", fixtureElement);

        if (!fixtureElement) {
            console.log("--- Click was outside a knockout fixture.");
            return;
        }

        const team1Id = fixtureElement.dataset.team1Id;
        const team2Id = fixtureElement.dataset.team2Id;
        const stage = fixtureElement.dataset.stage;
        console.log(`--- Fixture data: team1Id=${team1Id}, team2Id=${team2Id}, stage=${stage}`);

        if (team1Id && team2Id && stage) {
            console.log(`+++ Valid fixture clicked. Calling fetchFixtureDetails...`);
            fetchFixtureDetails(team1Id, team2Id, stage, event);
        } else {
            console.error("!!! Missing required data attributes (team1Id, team2Id, or stage) on clicked fixture:", fixtureElement.dataset);
            showTooltip('<p style="color: red; font-weight: bold;">Error: Fixture data is incomplete.</p>', event);
        }
    }

    // --- Gắn Listener vào Container Chung (Event Delegation) ---
    if (knockoutContainer) {
        console.log("--- Attaching click listener to knockoutContainer:", knockoutContainer);
        knockoutContainer.addEventListener('click', handleFixtureClick);
        console.log("--- Click listener successfully attached to knockoutContainer.");
    } else {
        console.error("!!! CRITICAL: Knockout container (#contentArea or specified container) not found. Event listener cannot be attached!");
    }


    // --- Fetch dữ liệu chi tiết từ API ---
    function fetchFixtureDetails(team1Id, team2Id, stage, clickEvent) {
        console.log(`--- fetchFixtureDetails called for ${stage}: Team ${team1Id} vs Team ${team2Id}`);
        console.log("--- Showing 'Loading...' tooltip.");
        showTooltip('<p>Loading details...</p>', clickEvent);

        const apiUrl = `/api/fixture-details?team1_id=${team1Id}&team2_id=${team2Id}&stage=${stage}`;
        console.log(`--- Fetching API URL: ${apiUrl}`);

        fetch(apiUrl)
            .then(response => {
                console.log(`--- API Response Status: ${response.status} for ${apiUrl}`);
                if (!response.ok) {
                    return response.text().then(text => {
                        console.error(`--- API Error Response Text: ${text}`);
                        throw new Error(`Server error ${response.status}: ${text || response.statusText}`);
                    });
                }
                return response.json();
            })
            .then(legs => {
                console.log("--- API Fetch successful. Data received:", legs);
                displayFixtureDetailsInTooltip(legs, team1Id, team2Id, stage, clickEvent);
            })
            .catch(error => {
                console.error('--- API Fetch or Processing error:', error);
                showTooltip(`<p style='color:red; font-weight: bold;'>Error loading details:</p><p style='font-size: 0.9em;'>${error.message}</p>`, clickEvent);
            });
    }

    // --- Hiển thị chi tiết các lượt đấu trong Tooltip ---
    function displayFixtureDetailsInTooltip(legs, originalTeam1Id, originalTeam2Id, stage, clickEvent) {
        console.log("--- displayFixtureDetailsInTooltip rendering details...");

        if (!Array.isArray(legs) || legs.length === 0) {
            console.warn("--- No valid 'legs' data received to display.");
            showTooltip('<p>No match details found for this fixture.</p>', clickEvent);
            return;
        }

        let detailsHtml = '';
        try {
            legs.forEach((leg, index) => {
                let legTitle = stage;
                if (legs.length > 1) { legTitle = `Leg ${index + 1}`; }
                else if (stage === 'FINAL') { legTitle = 'Final'; }

                const homeScore = leg.HomeScore !== null ? leg.HomeScore : '-';
                const awayScore = leg.AwayScore !== null ? leg.AwayScore : '-';
                const homeCrest = leg.HomeTeamCrest || '';
                const awayCrest = leg.AwayTeamCrest || '';
                const homeName = leg.HomeTeamName || 'TBD';
                const awayName = leg.AwayTeamName || 'TBD';
                const dateTimeStr = leg.MatchDateTimeStr || 'Date TBD';
                const status = leg.Status || 'N/A';

                // Tạo HTML - Đã xóa comment thừa ở dòng span đội khách
                detailsHtml += `
                    <div class="tooltip-leg">
                        <h3>${legTitle}</h3>
                        <p>
                            <span class="tooltip-teams">
                                ${homeCrest ? `<img src="${homeCrest}" alt="${homeName} logo" class="team-crest-tooltip">` : ''}
                                ${homeName}
                            </span>
                            <span class="tooltip-score">${homeScore} - ${awayScore}</span>
                            <span class="tooltip-teams" style="justify-content: flex-end;">
                                ${awayName}
                                ${awayCrest ? `<img src="${awayCrest}" alt="${awayName} logo" class="team-crest-tooltip">` : ''}
                            </span>
                        </p>
                        <p class="tooltip-match-meta">
                            <span>${dateTimeStr}</span>
                            <span class="tooltip-status">(${status})</span>
                        </p>
                    </div>`;
            });

            // --- Tính toán và hiển thị Tổng tỷ số ---
            if (legs.length === 2 && legs[0]?.Status === 'Finished' && legs[1]?.Status === 'Finished') {
                console.log("--- Calculating aggregate score...");
                let team1AggScore = 0;
                let team2AggScore = 0;
                let team1DisplayName = 'Team 1';
                let team2DisplayName = 'Team 2';

                legs.forEach(leg => {
                    const legHomeId = leg.HomeTeamID;
                    const legAwayId = leg.AwayTeamID;
                    const legHomeScore = parseInt(leg.HomeScore) || 0;
                    const legAwayScore = parseInt(leg.AwayScore) || 0;

                    if (legHomeId == originalTeam1Id && leg.HomeTeamName !== 'TBD') team1DisplayName = leg.HomeTeamName;
                    else if (legAwayId == originalTeam1Id && leg.AwayTeamName !== 'TBD') team1DisplayName = leg.AwayTeamName;
                    if (legHomeId == originalTeam2Id && leg.HomeTeamName !== 'TBD') team2DisplayName = leg.HomeTeamName;
                    else if (legAwayId == originalTeam2Id && leg.AwayTeamName !== 'TBD') team2DisplayName = leg.AwayTeamName;

                    if (legHomeId == originalTeam1Id) team1AggScore += legHomeScore;
                    else if (legAwayId == originalTeam1Id) team1AggScore += legAwayScore;
                    if (legHomeId == originalTeam2Id) team2AggScore += legHomeScore;
                    else if (legAwayId == originalTeam2Id) team2AggScore += legAwayScore;
                });

                console.log(`--- Aggregate calculated: ${team1DisplayName} ${team1AggScore} - ${team2AggScore} ${team2DisplayName}`);
                detailsHtml += `
                    <div class="aggregate-score-tooltip">
                        <strong>Aggregate:</strong>
                        ${team1AggScore} - ${team2AggScore}
                    </div>`;
            }

            console.log("--- Rendering generated HTML to tooltip.");
            showTooltip(detailsHtml, clickEvent);

        } catch (error) {
            console.error("--- Error creating tooltip HTML:", error);
            showTooltip('<p style="color: red;">Error displaying match details.</p>', clickEvent);
        }
    }


    // --- Logic ẩn tooltip khi click ra ngoài ---
    document.addEventListener('click', function(event) {
        if (tooltipElement && tooltipElement.classList.contains('visible')) {
            const clickedFixture = event.target.closest('.fixture.knockout-fixture');
            const clickedInsideTooltip = tooltipElement.contains(event.target);

            if (!clickedFixture && !clickedInsideTooltip) {
                console.log("--- Hiding tooltip: Click detected outside relevant elements.");
                hideTooltip();
            } else {
                 console.log("--- Click inside fixture or tooltip, keeping tooltip visible.");
            }
        }
    }, true);

    // --- Ẩn tooltip khi nhấn Esc ---
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && tooltipElement && tooltipElement.classList.contains('visible')) {
             console.log("--- Hiding tooltip: Escape key pressed.");
            hideTooltip();
        }
     });

    console.log(">>> Knockout script setup complete.");

});