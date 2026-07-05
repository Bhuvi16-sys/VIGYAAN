// VIGYAAN Driver Console Application 

const API_DRIVER = "http://localhost:5001";
const API_OBD    = "http://localhost:5002";
const API_CONTEXT = "http://localhost:5000";

let activePhoneSimulation = false;
let audioContext = null;
let beepInterval = null;

//Video stream with auto-retry 
function initVideoStream() {
    const videoImg   = document.getElementById("video-img");
    const placeholder = document.getElementById("video-placeholder");

    function loadStream() {
        // Add timestamp to bust cache and force reconnect
        videoImg.src = `${API_DRIVER}/video_feed?t=${Date.now()}`;
    }

    videoImg.onload = () => {
        placeholder.style.display = "none";
        videoImg.style.display    = "block";
    };

    videoImg.onerror = () => {
        videoImg.style.display    = "none";
        placeholder.style.display = "flex";
        // Retry after 2 seconds
        setTimeout(loadStream, 2000);
    };

    loadStream();
}

// Initialize
document.addEventListener("DOMContentLoaded", () => {
    initAuth();
    initVideoStream();
    startPolling();
});

function handleVideoError() {
    // Kept for HTML compatibility — initVideoStream handles it now
}

// Polling Loops 

function startPolling() {
    setInterval(pollDriverStatus, 150);
    setInterval(pollOBDStatus, 1000);
    setInterval(pollContextStatus, 1000);
}

async function pollDriverStatus() {
    try {
        const res = await fetch(`${API_DRIVER}/driver/status`);
        if (!res.ok) throw new Error("API error");
        const data = await res.json();
        updateDriverUI(data);
        updateConnectionStatus(true, "SYSTEM CONNECTED");
    } catch (err) {
        updateConnectionStatus(false, "DRIVER ENGINE OFFLINE");
        resetDriverUI();
    }
}

async function pollOBDStatus() {
    try {
        const res = await fetch(`${API_OBD}/obd/status`);
        if (!res.ok) throw new Error("API error");
        const data = await res.json();
        updateOBDUI(data);
    } catch (err) {
        resetOBDUI();
    }
}

async function pollContextStatus() {

    try {

        const res = await fetch("http://localhost:5000/risk?debug=true");

        if (!res.ok) return;

        const data = await res.json();

        updateHazardUI(data.normalized.road_hazard_module);

    }

    catch (err) {

        console.error("Context Engine:", err);

    }

}

//UI Update Methods 

function updateConnectionStatus(isConnected, message) {
    const dot = document.getElementById("connection-dot");
    const txt = document.getElementById("connection-text");
    dot.className  = isConnected ? "pulse-dot connected" : "pulse-dot disconnected";
    txt.textContent = message;
}

function updateDriverUI(data) {
    if (!data.face_detected) {
        resetDriverUI();
        const badge = document.getElementById("camera-badge");
        badge.textContent   = "NO FACE DETECTED";
        badge.style.borderColor = "var(--accent-yellow)";
        badge.style.color       = "var(--accent-yellow)";
        return;
    }

    const badge = document.getElementById("camera-badge");
    badge.textContent   = "WEBCAM ACTIVE";
    badge.style.borderColor = "var(--accent-cyan)";
    badge.style.color       = "var(--accent-cyan)";

    setGaugeValue("gauge-fatigue", "val-fatigue", data.fatigue_score);
    setGaugeValue("gauge-distract", "val-distract", data.distraction_score);

    const raw = data.raw_signals;
    document.getElementById("sig-ear").textContent     = raw.ear;
    document.getElementById("sig-closure").textContent = `${raw.eye_closure_duration_sec.toFixed(1)}s`;
    document.getElementById("sig-blink").textContent   = `${raw.blink_rate_per_min} bpm`;
    document.getElementById("sig-yawn").textContent    = `${raw.yawn_count_last_60s}`;

    document.getElementById("pose-pitch").textContent = `${Math.round(raw.head_pose.pitch_deg)}°`;
    document.getElementById("pose-yaw").textContent   = `${Math.round(raw.head_pose.yaw_deg)}°`;
    document.getElementById("pose-roll").textContent  = `${Math.round(raw.head_pose.roll_deg)}°`;

    //Behaviour badge 
    updateBehaviourBadge(data.behavior_category, data.confidence_score);

    //Alerts 
    const isMicrosleep    = raw.eye_closure_duration_sec >= 2.0;
    const isPhoneUse      = data.behavior_category === "phone_use";
    const alertThreshold  = data.alert_threshold || 55;
    const isCritical      = isMicrosleep || isPhoneUse ||
                            data.distraction_score >= alertThreshold ||
                            data.fatigue_score > 65;

    document.getElementById("alarm-overlay").classList.toggle("active", isCritical);
    triggerAudioWarning(isCritical);

    updateFusedRisk(data.fatigue_score, data.distraction_score, isPhoneUse);
}

function updateBehaviourBadge(category, confidence) {
    const el = document.getElementById("behaviour-badge");
    if (!el) return;

    const labels = {
        "normal":       { text: "● NORMAL",        color: "var(--accent-green)"  },
        "looking_away": { text: "◉ LOOKING AWAY",  color: "var(--accent-yellow)" },
        "phone_use":    { text: "⚠ PHONE USE",      color: "var(--accent-red)"    },
        "eyes_closed":  { text: "● EYES CLOSED",   color: "var(--accent-red)"    },
    };
    const info = labels[category] || { text: category.toUpperCase(), color: "var(--text-muted)" };
    el.textContent = `${info.text}  (${Math.round(confidence * 100)}%)`;
    el.style.color = info.color;
}

function updateOBDUI(data) {
    const scenBadge = document.getElementById("obd-scenario-lbl");
    scenBadge.textContent = `SCENARIO: ${data.scenario.toUpperCase()}`;
    scenBadge.style.color = data.scenario === "critical" ? "var(--accent-red)"
                          : data.scenario === "degraded" ? "var(--accent-yellow)"
                          : "var(--accent-green)";

    // Apply vehicle-specific modifications for Odometer & Health parameters
    let odoValue = data.telemetry.odometer_km;
    let engineType = "Petrol";
    let modelYear = "N/A";
    let brakeHealth = data.health.brake;

    if (vehicleProfile) {
        // 1. Dynamic Odometer offset
        odoValue = Math.round((vehicleProfile.odometer || 45000) + data.telemetry.trip_km);
        
        // 2. Engine & Fuel Type
        engineType = vehicleProfile.fuel || "Petrol";
        
        // 3. Model Year
        modelYear = vehicleProfile.year || "N/A";

        // 4. Custom prediction updates based on Year (Older vehicles deterioration)
        if (typeof vehicleProfile.year === 'number' && vehicleProfile.year < 2018) {
            const yearDiff = 2018 - vehicleProfile.year;
            // Deduct up to 15% from brake health depending on age
            const brakeDeduction = Math.min(15, yearDiff * 1.5);
            brakeHealth = Math.max(0, Math.round(brakeHealth - brakeDeduction));
        }
    }

    document.getElementById("obd-speed").textContent   = Math.round(data.obd.speed_kmh);
    document.getElementById("obd-rpm").textContent     = data.obd.rpm;
    document.getElementById("obd-battery").textContent = data.obd.battery_voltage.toFixed(2);
    document.getElementById("obd-coolant").textContent = Math.round(data.obd.coolant_temp_c);
    
    // Render predictions
    document.getElementById("obd-brakes").textContent  = brakeHealth;
    document.getElementById("obd-tires").textContent   = data.health.tire;
    document.getElementById("obd-odometer").textContent = odoValue;
    document.getElementById("obd-engine-type").textContent = engineType;
    document.getElementById("obd-model-year").textContent = modelYear;

    // updateHazardUI(data.scenario);
}

function updateHazardUI(roadHazard) {

    const box   = document.getElementById("hazard-box");
    const icon  = document.getElementById("hazard-icon");
    const title = document.getElementById("hazard-title");
    const desc  = document.getElementById("hazard-desc");

    if (!roadHazard || !roadHazard.valid) {

        box.className = "hazard-indicator";

        icon.textContent = "✔";

        title.textContent = "No Hazards Detected";

        desc.textContent = "Road conditions appear optimal.";

        return;
    }

    const details = roadHazard.details;

    box.className = "hazard-indicator warning";

    icon.textContent = "⚠";

    const count = details.hazard_count || 1;

    title.textContent =
    `${count} Hazard${count > 1 ? "s" : ""}: ${details.hazard_sub_type || details.hazard_type}`;

    desc.textContent =
        `Distance: ${details.distance_m.toFixed(1)} m | Severity: ${details.severity}`;
}

function updateFusedRisk(fatigue, distraction, phoneUse) {
    const scoreCircle = document.querySelector(".fusion-score-circle");
    const valEl   = document.getElementById("fusion-risk-val");
    const titleEl = document.getElementById("fusion-alert-title");
    const recsEl  = document.getElementById("fusion-recs");

    let score = Math.max(fatigue, distraction);
    if (phoneUse) score = Math.max(score, 90);
    valEl.textContent = score;

    if (score >= 70) {
        scoreCircle.style.borderColor = "var(--accent-red)";
        scoreCircle.style.boxShadow   = "0 0 15px var(--accent-red-glow)";
        titleEl.textContent = "CRITICAL RISK STATUS";
        recsEl.textContent  = "Action: Stop driving immediately and pull over.";
    } else if (score >= 40) {
        scoreCircle.style.borderColor = "var(--accent-yellow)";
        scoreCircle.style.boxShadow   = "0 0 15px var(--accent-yellow-glow)";
        titleEl.textContent = "MODERATE RISK WARNING";
        recsEl.textContent  = "Action: Reduce speed, keep focus on the road.";
    } else {
        scoreCircle.style.borderColor = "var(--accent-green)";
        scoreCircle.style.boxShadow   = "0 0 15px var(--accent-green-glow)";
        titleEl.textContent = "System Status Nominal";
        recsEl.textContent  = "Driver is attentive and vehicle is healthy.";
    }
}

//Resets 

function resetDriverUI() {
    setGaugeValue("gauge-fatigue",  "val-fatigue",  0);
    setGaugeValue("gauge-distract", "val-distract", 0);
    ["sig-ear","sig-closure","sig-blink","sig-yawn",
     "pose-pitch","pose-yaw","pose-roll"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.textContent = "--";
    });
    document.getElementById("alarm-overlay").classList.remove("active");
    triggerAudioWarning(false);
}

function resetOBDUI() {
    document.getElementById("obd-scenario-lbl").textContent = "SCENARIO: OFFLINE";
    document.getElementById("obd-scenario-lbl").style.color = "var(--text-muted)";
    ["obd-speed","obd-rpm","obd-battery","obd-coolant","obd-brakes","obd-tires","obd-odometer","obd-engine-type","obd-model-year"]
        .forEach(id => { document.getElementById(id).textContent = "--"; });
    updateHazardUI("normal");
}

//SVG Gauge Helper 

function setGaugeValue(gaugeId, labelId, value) {
    const circle = document.getElementById(gaugeId);
    const label  = document.getElementById(labelId);
    const circumference = 264;
    const cleanVal = Math.max(0, Math.min(100, value));
    circle.style.strokeDashoffset = circumference - (cleanVal / 100) * circumference;
    label.textContent = value === -1 ? "--" : cleanVal;
    circle.style.stroke = cleanVal >= 70 ? "var(--accent-red)"
                        : cleanVal >= 40 ? "var(--accent-yellow)"
                        : "var(--accent-green)";
}

//Control Handlers 

async function togglePhoneSimulation() {
    const btn = document.getElementById("btn-toggle-phone");
    const txt = document.getElementById("phone-sim-status");
    activePhoneSimulation = !activePhoneSimulation;

    try {
        const res = await fetch(`${API_DRIVER}/driver/simulate_phone`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ simulate: activePhoneSimulation })
        });
        if (res.ok) {
            btn.classList.toggle("active", activePhoneSimulation);
            txt.textContent = activePhoneSimulation ? "ON" : "OFF";
        }
    } catch (err) {
        console.error("Failed to send phone simulation toggle", err);
    }
}

async function setOBDScenario(scenario) {
    document.querySelectorAll(".btn-scen").forEach(b => b.classList.remove("active"));
    try {
        const res = await fetch(`${API_OBD}/obd/scenario`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ scenario })
        });
        if (res.ok) document.getElementById(`scen-${scenario}`).classList.add("active");
    } catch (err) {
        console.error("Failed to set OBD scenario", err);
    }
}

//Audio Warning 

function triggerAudioWarning(enable) {
    if (enable) {
        if (beepInterval) return;
        if (!audioContext)
            audioContext = new (window.AudioContext || window.webkitAudioContext)();
        beepInterval = setInterval(() => playBeep(880, 0.15), 600);
    } else {
        if (beepInterval) { clearInterval(beepInterval); beepInterval = null; }
    }
}

function playBeep(frequency, duration) {
    if (!audioContext) return;
    try {
        const osc = audioContext.createOscillator();
        const gain = audioContext.createGain();
        osc.connect(gain);
        gain.connect(audioContext.destination);
        osc.type = "sine";
        osc.frequency.value = frequency;
        gain.gain.setValueAtTime(0.3, audioContext.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + duration);
        osc.start();
        osc.stop(audioContext.currentTime + duration);
    } catch (e) {
        console.warn("Audio playback error:", e);
    }
}

// ── Firebase Auth & Vehicle Profile Client-Side Integration ───────────────────
let vehicleProfile = null;

function initAuth() {
    if (typeof auth !== 'undefined') {
        auth.onAuthStateChanged((user) => {
            if (user) {
                document.getElementById("user-email-display").textContent = user.email;
                fetchVehicleProfileFirestore(user.uid);
            } else {
                checkLocalStorageProfile();
            }
        });
    } else {
        checkLocalStorageProfile();
    }
}

function checkLocalStorageProfile() {
    const localProfile = localStorage.getItem('vigyaan_vehicle_profile');
    if (localProfile) {
        vehicleProfile = JSON.parse(localProfile);
        updateProfileUI(vehicleProfile.make, "Guest User", vehicleProfile.year);
    } else {
        window.location.href = '/index.html';
    }
}

function fetchVehicleProfileFirestore(uid) {
    if (typeof db !== 'undefined') {
        db.collection("users").doc(uid).collection("vehicle").doc("info").get()
            .then((doc) => {
                if (doc.exists) {
                    vehicleProfile = doc.data();
                    updateProfileUI(vehicleProfile.make, null, vehicleProfile.year);
                } else {
                    checkLocalStorageProfile();
                }
            })
            .catch((err) => {
                console.error("Firestore read error:", err);
                checkLocalStorageProfile();
            });
    } else {
        checkLocalStorageProfile();
    }
}

function updateProfileUI(make, email, year) {
    const emailDisplay = document.getElementById("user-email-display");
    const vehDisplay = document.getElementById("user-vehicle-display");
    
    if (email && emailDisplay) {
        emailDisplay.textContent = email;
    }
    if (vehDisplay) {
        vehDisplay.textContent = `${make} (${year})`;
    }
}

function handleSignOut() {
    localStorage.removeItem('vigyaan_vehicle_profile');
    if (typeof auth !== 'undefined') {
        auth.signOut()
            .then(() => {
                window.location.href = '/index.html';
            })
            .catch((err) => {
                window.location.href = '/index.html';
            });
    } else {
        window.location.href = '/index.html';
    }
}