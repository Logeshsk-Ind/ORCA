// =========================================================
// ORCA — FRONTEND APPLICATION (HACKATHON FINAL)
// =========================================================

const API_URL = "/api/chat";

let oceanMap = null;
let stationMarker = null;
let oceanChart = null;
let weatherChart = null;
let riskChart = null;
let basemapLayer = null;
let activeMapView = "leaflet";
let selectedPoint = {
    lat: 15.49,
    lon: 73.82,
    name: "Goa Offshore Node",
};

let DEFAULT_BBOX = {
    lat_min: 13.49,
    lat_max: 17.49,
    lon_min: 71.82,
    lon_max: 75.82
};


// =========================================================
// PAGE INITIALIZATION & SIDEBAR & GRAPH SETUP
// =========================================================

document.addEventListener("DOMContentLoaded", function() {
    console.log("ORCA frontend loaded.");

    const locationSearch = document.getElementById("locationSearch");
    if (locationSearch) {
        locationSearch.addEventListener("submit", function (event) {
            event.preventDefault();
            const query = document.getElementById("locationQuery");
            if (query) searchLocations(query.value.trim());
        });
    }

    const themeToggle = document.getElementById("themeToggle");
    if (themeToggle) {
        themeToggle.addEventListener("click", function () {
            const isDark = document.body.classList.toggle("dark-theme");
            themeToggle.textContent = isDark ? "☼" : "☾";
            themeToggle.setAttribute(
                "aria-label",
                isDark ? "Switch to light theme" : "Switch to dark theme"
            );
        });
    }

    document.addEventListener("fullscreenchange", function () {
        if (oceanMap) setTimeout(function () { oceanMap.invalidateSize(true); }, 100);
    });

    const queryInput = document.getElementById("queryInput");
    if (queryInput) {
        queryInput.addEventListener("keydown", function (event) {
            if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                runAnalysis();
            }
        });
    }

    const sidebarButtons = document.querySelectorAll(".sidebar-nav button[data-target]");
    sidebarButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            sidebarButtons.forEach(function (item) {
                item.classList.remove("active");
                item.removeAttribute("aria-current");
            });
            button.classList.add("active");
            button.setAttribute("aria-current", "location");

            const target = document.getElementById(button.dataset.target);
            if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
        });
    });

    const basemapSelect = document.getElementById("basemapSelect");
    if (basemapSelect) {
        basemapSelect.addEventListener("change", function () {
            setBasemap(basemapSelect.value);
        });
    }

    document.querySelectorAll(".map-view-controls button[data-map-view]").forEach(
        function (button) {
            button.addEventListener("click", function () {
                setMapView(button.dataset.mapView);
            });
        }
    );

    if (typeof Chart !== "undefined") {
        const sstCanvas = document.getElementById("oceanChart");
        if (sstCanvas) {
            oceanChart = new Chart(sstCanvas, {
            type: 'line',
            data: {
                labels: [],
                datasets: [
                    {
                        label: 'Observed SST (°C)',
                        data: [],
                        borderColor: '#005b9f',
                        tension: 0.4,
                        yAxisID: 'y',
                        spanGaps: false
                    },
                    {
                        label: 'Trend outlook SST (°C)',
                        data: [],
                        borderColor: '#28a5d8',
                        borderDash: [6, 4],
                        tension: 0.4,
                        yAxisID: 'y',
                        spanGaps: false
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: { type: 'linear', display: true, position: 'left', title: { display: true, text: 'SST (°C)' } }
                }
            }
            });
        }

        const weatherCanvas = document.getElementById("weatherChart");
        if (weatherCanvas) {
            weatherChart = new Chart(weatherCanvas, {
                type: "line",
                data: {
                    labels: [],
                    datasets: [
                        {
                            label: "Daily minimum (°C)",
                            data: [],
                            borderColor: "#28a5d8",
                            tension: 0.3,
                        },
                        {
                            label: "Daily maximum (°C)",
                            data: [],
                            borderColor: "#d97732",
                            tension: 0.3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            title: { display: true, text: "Air temperature (°C)" },
                        },
                    },
                },
            });
        }

        const riskCanvas = document.getElementById("riskChart");
        if (riskCanvas) {
            riskChart = new Chart(riskCanvas, {
                type: "bar",
                data: {
                    labels: ["Marine heat screening", "Chlorophyll screening"],
                    datasets: [{
                        label: "Screening level (1 = low, 3 = high)",
                        data: [null, null],
                        backgroundColor: ["#d97732", "#0878c0"],
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            min: 0,
                            max: 3,
                            ticks: { stepSize: 1 },
                            title: { display: true, text: "Screening level" },
                        },
                    },
                },
            });
        }
    }
});


// =========================================================
// PAGE NAVIGATION
// =========================================================

function launchDashboard() {
    const landingPage = document.getElementById("landingPage");
    const dashboardPage = document.getElementById("dashboardPage");

    if (landingPage) {
        landingPage.classList.add("hidden");
        landingPage.style.display = "none";
    }

    if (dashboardPage) {
        dashboardPage.classList.remove("hidden");
        dashboardPage.style.display = "flex";
    }

    setTimeout(function() {
        initializeMap();
        loadWeather(15.49, 73.82);
    }, 300);
}

function launchDashboardWithQuery() {
    const landingQuery = document.getElementById("landingQuery");
    const queryInput = document.getElementById("queryInput");
    const query = landingQuery ? landingQuery.value.trim() : "";

    launchDashboard();

    if (query && queryInput) {
        queryInput.value = query;
        setTimeout(function() {
            runAnalysis();
        }, 700);
    }
}

function scrollToAsk() {
    const askSection = document.getElementById("askSection");
    if (askSection) askSection.scrollIntoView({ behavior: "smooth" });
}

function useLandingSuggestion(text) {
    const landingQuery = document.getElementById("landingQuery");
    if (landingQuery) {
        landingQuery.value = text;
        landingQuery.focus();
    }
}


// =========================================================
// MAP INITIALIZATION
// =========================================================

function initializeMap() {
    const mapElement = document.getElementById("oceanMap");
    if (!mapElement) return;

    if (oceanMap !== null) {
        oceanMap.invalidateSize(true);
        return;
    }

    oceanMap = L.map("oceanMap", { zoomControl: true }).setView([15.49, 73.82], 6);

    basemapLayer = L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        { maxZoom: 16, attribution: "&copy; Esri" }
    ).addTo(oceanMap);

    stationMarker = L.circleMarker(
        [selectedPoint.lat, selectedPoint.lon],
        { radius: 8, color: "#ffffff", weight: 3, fillColor: "#008b68", fillOpacity: 1 }
    ).addTo(oceanMap);
    updateSelectedPointLabel();

    // Click Interactivity
    oceanMap.on("click", function (e) {
        const lat = e.latlng.lat;
        const lon = e.latlng.lng;
        selectRegion(lat, lon, "Region near " + formatCoordinates(lat, lon));
        const queryInput = document.getElementById("queryInput");
        if (queryInput) {
            queryInput.value = "Analyze marine conditions at " + lat.toFixed(2) + " N, " + lon.toFixed(2) + " E";
        }
    });

    setTimeout(function() {
        if (oceanMap) oceanMap.invalidateSize(true);
    }, 500);
}

function selectRegion(lat, lon, locationName) {
    selectedPoint = {
        lat: lat,
        lon: lon,
        name: locationName || "Selected analysis point",
    };
    DEFAULT_BBOX = {
        lat_min: Math.max(-90, lat - 2),
        lat_max: Math.min(90, lat + 2),
        lon_min: Math.max(-180, lon - 2),
        lon_max: Math.min(180, lon + 2)
    };
    updateSelectedLocation(lat, lon, locationName);
    if (oceanMap) {
        oceanMap.setView([lat, lon], Math.max(oceanMap.getZoom(), 6));
        if (stationMarker) oceanMap.removeLayer(stationMarker);
        stationMarker = L.circleMarker(
            [lat, lon],
            { radius: 9, color: "#ffffff", weight: 3, fillColor: "#008b68", fillOpacity: 1 }
        ).addTo(oceanMap);
        updateSelectedPointLabel();
        stationMarker.openPopup();
    }
    updateWindyMapLocation();
    loadWeather(lat, lon);
}

function updateSelectedPointLabel() {
    if (!stationMarker) return;
    const popup = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = selectedPoint.name;
    const coordinates = document.createElement("div");
    coordinates.textContent = formatCoordinates(selectedPoint.lat, selectedPoint.lon);
    popup.append(name, coordinates);

    const tooltip = document.createElement("span");
    tooltip.textContent = selectedPoint.name;
    stationMarker
        .bindPopup(popup)
        .bindTooltip(tooltip, {
            permanent: true,
            direction: "top",
            className: "selected-location-tooltip",
        });
}

function setMapView(view) {
    if (view !== "leaflet" && view !== "windy") return;
    activeMapView = view;
    const windyContainer = document.getElementById("windyMapContainer");
    const mapElement = document.getElementById("oceanMap");
    const basemapSelect = document.getElementById("basemapSelect");

    if (windyContainer) windyContainer.classList.toggle("hidden", view !== "windy");
    if (mapElement) mapElement.classList.toggle("hidden", view !== "leaflet");
    if (basemapSelect) basemapSelect.disabled = view !== "leaflet";

    document.querySelectorAll(".map-view-controls button[data-map-view]").forEach(
        function (button) {
            const selected = button.dataset.mapView === view;
            button.classList.toggle("active", selected);
            button.setAttribute("aria-pressed", String(selected));
        }
    );

    if (view === "windy") updateWindyMapLocation();
    else if (oceanMap) setTimeout(function () { oceanMap.invalidateSize(true); }, 0);
}

function updateWindyMapLocation() {
    const label = document.getElementById("windyMapLocation");
    if (label) {
        label.textContent = selectedPoint.name + " · " +
            formatCoordinates(selectedPoint.lat, selectedPoint.lon);
    }

    if (activeMapView !== "windy") return;
    const frame = document.getElementById("windyMapFrame");
    if (!frame) return;
    const parameters = new URLSearchParams({
        lat: String(selectedPoint.lat),
        lon: String(selectedPoint.lon),
        detailLat: String(selectedPoint.lat),
        detailLon: String(selectedPoint.lon),
        width: "650",
        height: "450",
        zoom: "6",
        level: "surface",
        overlay: "wind",
        product: "gfs",
        marker: "true",
        calendar: "now",
        type: "map",
        location: "coordinates",
        metricWind: "default",
        metricTemp: "default",
    });
    frame.src = "https://embed.windy.com/embed2.html?" + parameters.toString();
}

function updateSelectedLocation(lat, lon, locationName) {
    const coordinates = formatCoordinates(lat, lon);
    setText("selectedPointName", locationName || "Selected analysis point");
    setText("selectedCoordinate", coordinates);
    setText("mapCoordinate", coordinates);
    setText("selectedSector", locationName || "Region near " + coordinates);
}

function formatCoordinates(lat, lon) {
    const latitude = Math.abs(lat).toFixed(2) + "° " + (lat < 0 ? "S" : "N");
    const longitude = Math.abs(lon).toFixed(2) + "° " + (lon < 0 ? "W" : "E");
    return latitude + ", " + longitude;
}

function setBasemap(kind) {
    const basemaps = {
        light: {
            url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            maxZoom: 16,
        },
        dark: {
            url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            maxZoom: 16,
        },
        ocean: {
            url: "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}",
            maxZoom: 13,
        },
    };
    const basemap = basemaps[kind];
    if (!basemap || !oceanMap) return;
    if (basemapLayer && oceanMap) oceanMap.removeLayer(basemapLayer);
    basemapLayer = L.tileLayer(basemap.url, {
        maxZoom: basemap.maxZoom,
        attribution: "&copy; Esri"
    }).addTo(oceanMap);
}

async function searchLocations(query) {
    const resultsContainer = document.getElementById("locationResults");
    if (!resultsContainer) return;
    resultsContainer.replaceChildren();
    resultsContainer.classList.remove("hidden");

    if (query.length < 2) {
        resultsContainer.textContent = "Enter at least two characters.";
        return;
    }

    resultsContainer.textContent = "Searching locations…";
    try {
        const response = await fetch("/api/geocode?q=" + encodeURIComponent(query));
        const data = await response.json();
        if (!response.ok || data.status !== "success") {
            throw new Error(data.detail || "Location search failed.");
        }

        resultsContainer.replaceChildren();
        if (!Array.isArray(data.results) || data.results.length === 0) {
            resultsContainer.textContent = "No matching locations found.";
            return;
        }

        data.results.forEach(function (location) {
            const button = document.createElement("button");
            button.type = "button";
            button.setAttribute("role", "option");
            const description = [location.name, location.admin1, location.country]
                .filter(Boolean)
                .join(", ");
            button.textContent = description;
            button.addEventListener("click", function () {
                selectRegion(
                    Number(location.latitude),
                    Number(location.longitude),
                    description
                );
                resultsContainer.classList.add("hidden");
                const input = document.getElementById("locationQuery");
                if (input) input.value = description;
            });
            resultsContainer.append(button);
        });
    } catch (error) {
        console.error("Location search failed:", error);
        resultsContainer.textContent = error instanceof Error
            ? error.message
            : "Location search is unavailable.";
    }
}

async function loadWeather(lat, lon) {
    const statusId = "weatherStatus";
    setText(statusId, "Loading forecast…");
    setText("windStatus", "LOADING");
    setText("forecastSource", "Loading Windy forecast…");
    renderForecastCards([]);
    try {
        const response = await fetch(
            "/api/weather?lat=" + encodeURIComponent(lat) +
            "&lon=" + encodeURIComponent(lon)
        );
        const data = await response.json();
        if (!response.ok || data.status !== "success") {
            throw new Error(data.detail || "Weather data is unavailable.");
        }

        const current = data.current || {};
        const temperature = getFiniteNumber(current.temperature_c);
        const windSpeed = getFiniteNumber(current.wind_speed_kmh);
        const windDegrees = getFiniteNumber(current.wind_direction_deg);
        const windGusts = getFiniteNumber(current.wind_gusts_kmh);
        setText("weatherCondition", current.condition || "Conditions unavailable");
        setText(
            "weatherTemperature",
            temperature == null ? "--" : temperature.toFixed(1) + "°C"
        );
        setText(statusId, current.time || "Current conditions");
        setText(
            "windValue",
            windSpeed == null ? "--" : windSpeed.toFixed(1) + " km/h"
        );
        setText("windDirection", formatWindDirection(windDegrees));
        setText("windStatus", windSpeed == null ? "NO DATA" : "10 M");
        setText(
            "windGusts",
            windGusts == null ? "--" : windGusts.toFixed(1) + " km/h"
        );
        setText("gustStatus", windGusts == null ? "NO DATA" : "10 M");
        setText("forecastSource", "Windy forecast · " + (data.timezone || "UTC"));
        updateWeatherForecast(data.daily);
    } catch (error) {
        console.error("Weather forecast failed:", error);
        setText("weatherCondition", "Unavailable");
        setText("weatherTemperature", "--");
        setText(statusId, error instanceof Error ? error.message : "Forecast unavailable");
        setText("windValue", "--");
        setText("windDirection", "Weather source unavailable");
        setText("windStatus", "NO DATA");
        setText("windGusts", "--");
        setText("gustStatus", "NO DATA");
        setText("weatherForecast", "Unavailable");
        setText("weatherRainCloud", "Retry after connectivity is restored");
        setText("forecastSource", "Forecast unavailable");
        updateWeatherForecast([]);
    }
}

function updateWeatherForecast(daily) {
    const days = Array.isArray(daily) ? daily.slice(0, 7) : [];
    renderForecastCards(days);

    if (weatherChart) {
        weatherChart.data.labels = days.map(function (day) {
            return formatForecastDate(day.date);
        });
        weatherChart.data.datasets[0].data = days.map(function (day) {
            return getFiniteNumber(day.temperature_min_c);
        });
        weatherChart.data.datasets[1].data = days.map(function (day) {
            return getFiniteNumber(day.temperature_max_c);
        });
        weatherChart.update();
    }

    const firstDay = days[0];
    if (!firstDay) {
        setText("weatherForecast", "No forecast");
        setText("weatherRainCloud", "Daily outlook unavailable");
        setText("weatherTrendSummary", "Forecast unavailable");
        return;
    }

    const low = getFiniteNumber(firstDay.temperature_min_c);
    const high = getFiniteNumber(firstDay.temperature_max_c);
    const range = low == null || high == null
        ? "--"
        : Math.round(low) + "–" + Math.round(high) + "°C";
    const rainProbability = getFiniteNumber(firstDay.precipitation_probability_pct);
    setText("weatherForecast", range);
    setText(
        "weatherRainCloud",
        (firstDay.condition || "Daily outlook") +
        (rainProbability == null ? "" : " · rain chance " + Math.round(rainProbability) + "%")
    );
    setText("weatherTrendSummary", days.length + "-day forecast");
}

function renderForecastCards(days) {
    const container = document.getElementById("forecastCards");
    if (!container) return;
    container.replaceChildren();

    if (!days.length) {
        const empty = document.createElement("div");
        empty.className = "forecast-empty";
        empty.textContent = "No daily forecast is available.";
        container.append(empty);
        return;
    }

    days.forEach(function (day) {
        const card = document.createElement("article");
        card.className = "forecast-day";

        const date = document.createElement("strong");
        date.textContent = formatForecastDate(day.date);
        const condition = document.createElement("span");
        condition.textContent = day.condition || "Conditions unavailable";
        const range = document.createElement("span");
        const low = getFiniteNumber(day.temperature_min_c);
        const high = getFiniteNumber(day.temperature_max_c);
        range.textContent = low == null || high == null
            ? "Temperature unavailable"
            : Math.round(low) + "° / " + Math.round(high) + "°C";

        card.append(date, condition, range);
        container.append(card);
    });
}

function formatForecastDate(value) {
    if (!value) return "Unknown date";
    const date = new Date(String(value) + "T00:00:00Z");
    if (!Number.isFinite(date.getTime())) return String(value);
    return new Intl.DateTimeFormat(undefined, {
        weekday: "short",
        timeZone: "UTC",
    }).format(date);
}

function formatWindDirection(degrees) {
    if (degrees == null) return "Direction unavailable";
    const directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
    const compass = directions[Math.round(degrees / 22.5) % directions.length];
    return compass + " · " + Math.round(degrees) + "°";
}

async function toggleMapFullscreen() {
    const panel = document.querySelector(".map-panel");
    if (!panel) return;
    try {
        if (document.fullscreenElement) {
            await document.exitFullscreen();
        } else {
            await panel.requestFullscreen();
        }
    } catch (error) {
        console.error("Map fullscreen toggle failed:", error);
    }
}


// =========================================================
// RUN ORCA ANALYSIS
// =========================================================

async function runAnalysis() {
    const queryInput = document.getElementById("queryInput");
    const query = queryInput ? queryInput.value.trim() : "";

    if (!query) {
        alert("Please enter a question for ORCA.");
        return;
    }

    const loadingOverlay = document.getElementById("loadingOverlay");
    if (loadingOverlay) loadingOverlay.classList.remove("hidden");

    const tracePrompt = document.getElementById("tracePrompt");
    if (tracePrompt) tracePrompt.textContent = query;

    try {
        const response = await fetch(API_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query: query, bbox: DEFAULT_BBOX })
        });

        const data = await response.json();
        if (!response.ok || data.status !== "success") {
            const detail = Array.isArray(data.detail)
                ? data.detail.map(function (item) { return item.msg; }).join("; ")
                : data.detail;
            throw new Error(
                detail || data.message || "Backend returned " + response.status
            );
        }

        data.originalQuery = query;
        updateDashboard(data);

    } catch (error) {
        console.error("ORCA error:", error);
        const advisoryContent = document.getElementById("advisoryContent");
        if (advisoryContent) {
            advisoryContent.replaceChildren();
            const errorPanel = document.createElement("div");
            errorPanel.className = "advisory-placeholder";
            const heading = document.createElement("h4");
            heading.textContent = "Analysis failed";
            const message = document.createElement("p");
            message.textContent = error instanceof Error
                ? error.message
                : "An unexpected error occurred.";
            errorPanel.append(heading, message);
            advisoryContent.append(errorPanel);
        }
    } finally {
        if (loadingOverlay) loadingOverlay.classList.add("hidden");
    }
}


// =========================================================
// UPDATE DASHBOARD UI (CHAT & GRAPH)
// =========================================================

function updateDashboard(data) {
    console.log("Updating dashboard...", data);

    const sstVal = getFiniteNumber(
        data.sst_summary?.mean,
        data.sst_summary?.avg_sst,
        data.sst_summary?.average_sst_celsius,
        data.sst_summary?.metrics?.average_sst_celsius
    );
    const chlVal = getFiniteNumber(
        data.chl_summary?.chlor_a_mg_m3,
        data.chl_summary?.mean
    );
    const risk = String(data.chl_summary?.bloom_risk ?? "INDETERMINATE");

    // 1. UPDATE METRICS
    setText("sstValue", sstVal == null ? "--" : sstVal.toFixed(2));
    setText("mapSst", sstVal == null ? "--" : sstVal.toFixed(2) + " °C");
    setText("sstStatus", data.sst_summary?.status === "success" ? "READY" : "NO DATA");
    setText("sstDelta", data.sst_forecast?.status === "success"
        ? String(data.sst_forecast.direction || "Trend unavailable")
        : "No outlook");
    const sstProgress = document.getElementById("sstProgress");
    if (sstProgress) {
        sstProgress.style.width = sstVal == null
            ? "0%"
            : Math.min(Math.max(sstVal * 3, 10), 100) + "%";
    }

    setText("chlValue", chlVal == null ? "--" : chlVal.toFixed(2));
    setText("mapChl", chlVal == null ? "--" : chlVal.toFixed(2) + " mg/m³");
    setText("chlStatus", "→ " + risk);
    setText("chlMetricStatus", data.chl_summary?.status === "success" ? risk : "NO DATA");
    const chlProgress = document.getElementById("chlProgress");
    if (chlProgress) {
        chlProgress.style.width = chlVal == null
            ? "0%"
            : Math.min(Math.max(chlVal * 8, 10), 100) + "%";
        chlProgress.style.backgroundColor = risk.includes("HIGH") ? "#d84848" : "#008b68";
    }

    const riskSummary = data.risk_summary || {};
    const riskIndicators = riskSummary.indicators || {};
    const heatIndicator = riskIndicators.marine_heat_stress || {};
    const chlorophyllIndicator = riskIndicators.chlorophyll_screening || {};
    const evidenceCount = [heatIndicator, chlorophyllIndicator].filter(function (item) {
        return ["LOW", "MODERATE", "HIGH"].includes(item.level);
    }).length;
    setText("marineRiskValue", riskSummary.risk_level || "INSUFFICIENT DATA");
    setText(
        "riskExplanation",
        evidenceCount
            ? String(evidenceCount) + " of 2 indicators have usable data. Screening only; not an advisory."
            : "Usable SST anomaly and chlorophyll measurements are not available."
    );
    setText("riskCoverage", String(evidenceCount) + " / 2 indicators");
    setText("healthScore", String(evidenceCount));
    setText(
        "healthExplanation",
        evidenceCount === 2
            ? "Both screening indicators have usable measurements."
            : evidenceCount === 1
                ? "Only one screening indicator has usable measurements."
                : "No screening indicators have usable measurements."
    );
    setText("healthCoverage", riskSummary.coverage || "none");
    updateRiskChart(heatIndicator, chlorophyllIndicator);

    // 2. CONVERSATIONAL CHAT UI
    const advisoryContent = document.getElementById("advisoryContent");
    const userQuestion = data.originalQuery || "Analyze current coordinates.";

    if (advisoryContent) {
        let advisoryText = typeof data.advisory === "object" ? (data.advisory.advisory || JSON.stringify(data.advisory)) : data.advisory;
        if (!advisoryText) advisoryText = "I have analyzed the marine data for this sector.";

        if (advisoryContent.innerHTML.includes("advisory-placeholder")) {
            advisoryContent.innerHTML = "";
        }
        
        const newChatBlock = "<div class='advisory-result' style='margin-bottom: 15px; padding-bottom: 15px; border-bottom: 1px solid #eaeaea;'>" +
            "<div style='color: #444; font-weight: 600; margin-bottom: 8px;'>👤 You: " + escapeHtml(userQuestion) + "</div>" +
            "<div style='display: flex; gap: 10px; margin-top: 8px;'>" +
                "<div style='color: #008b68; font-size: 1.2rem;'>◉</div>" +
                "<div>" +
                    "<h4 style='margin: 0 0 4px 0; color: #008b68;'>ORCA AI:</h4>" +
                    "<p style='margin: 0; line-height: 1.5;'>" + escapeHtml(advisoryText) + "</p>" +
                "</div>" +
            "</div>" +
        "</div>";
        
        advisoryContent.innerHTML = newChatBlock + advisoryContent.innerHTML;
    }

    // 3. UPDATE AGENT TRACE
    updateAgentTrace(data.agent_trace || []);
    
    // 4. UPDATE GRAPH DYNAMICALLY
    if (oceanChart) {
        const forecast = data.sst_forecast || {};
        const observed = Array.isArray(forecast.observed) ? forecast.observed : [];
        const outlook = Array.isArray(forecast.forecast) ? forecast.forecast : [];
        const sstPoints = observed.concat(outlook);
        oceanChart.data.labels = sstPoints.map(function (point) {
            return point.date;
        });
        oceanChart.data.datasets[0].data = observed
            .map(function (point) { return getFiniteNumber(point.sst, point.sst_celsius); })
            .concat(outlook.map(function () { return null; }));
        oceanChart.data.datasets[1].data = observed
            .map(function () { return null; })
            .concat(outlook.map(function (point) {
                return getFiniteNumber(point.sst, point.sst_celsius);
            }));
        oceanChart.update();
        setText(
            "sstChartSource",
            observed.length || outlook.length
                ? "NOAA OISST · observation and trend outlook"
                : "NOAA OISST time series unavailable"
        );

        const direction = forecast.status === "success"
            ? forecast.direction || "Trend outlook available"
            : "Outlook unavailable";
        const change = forecast.change_over_outlook_celsius;
        const trendText = change == null
            ? String(direction)
            : String(direction) + " (" + Number(change).toFixed(2) + " °C outlook)";
        setText("trendSummary", trendText);
    } else {
        setText("trendSummary", "No SST time series available");
    }
    setText(
        "chlChartSource",
        data.chl_summary?.status === "success"
            ? "Regional chlorophyll mean · no time series provided"
            : "Chlorophyll dataset unavailable"
    );
    setText(
        "chlTrendSummary",
        chlVal == null ? "No measurement" : chlVal.toFixed(2) + " mg/m³ regional mean"
    );

    // 5. CLEAR CHAT INPUT
    const queryInput = document.getElementById("queryInput");
    if (queryInput) queryInput.value = "";
}

function updateRiskChart(heatIndicator, chlorophyllIndicator) {
    const levelValues = { LOW: 1, MODERATE: 2, HIGH: 3 };
    const heatLevel = levelValues[heatIndicator.level] || null;
    const chlorophyllLevel = levelValues[chlorophyllIndicator.level] || null;
    const count = [heatLevel, chlorophyllLevel].filter(function (value) {
        return value !== null;
    }).length;
    setText(
        "riskChartSource",
        count ? "Current screening · not a time series" : "No screening data available"
    );
    setText(
        "riskTrendSummary",
        count ? String(count) + " of 2 indicators available" : "Insufficient data"
    );
    if (riskChart) {
        riskChart.data.datasets[0].data = [heatLevel, chlorophyllLevel];
        riskChart.update();
    }
}


// =========================================================
// AGENT TRACE FORMATTING
// =========================================================

function updateAgentTrace(trace) {
    const container = document.getElementById("agentTrace");
    const count = document.getElementById("agentCount");
    if (!container) return;

    if (!Array.isArray(trace) || trace.length === 0) {
        container.innerHTML = "<div class='trace-empty'>ORCA analysis completed.</div>";
        if (count) count.textContent = "0";
        return;
    }

    if (count) count.textContent = trace.length;
    let traceHtml = "";
    
    for (let i = 0; i < trace.length; i++) {
        const item = trace[i];
        const name = item.agent || item.name || item.node || ("Agent " + (i + 1));
        const status = item.status || "Completed";
        
        traceHtml += "<div class='trace-agent' style='margin-bottom: 8px;'><span class='check'>✓</span><div style='display:flex; flex-direction:column;'><strong>" + escapeHtml(String(name)) + "</strong><small style='color: #666;'>" + escapeHtml(String(status)) + "</small></div></div>";
    }
    container.innerHTML = traceHtml;
}


// =========================================================
// HELPERS
// =========================================================

function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
}

function getFiniteNumber() {
    for (let i = 0; i < arguments.length; i++) {
        if (arguments[i] == null || arguments[i] === "") continue;
        const value = Number(arguments[i]);
        if (Number.isFinite(value)) return value;
    }
    return null;
}

function escapeHtml(value) {
    return String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}