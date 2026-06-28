/* ── VIGYAAN Driver Console Application ───────────────────────────────────── */

const API_DRIVER = "http://localhost:5001";
const API_OBD    = "http://localhost:5002";

let activePhoneSimulation = false;
let audioContext = null;
let beepInterval = null;

// Initialize
document.addEventListener("DOMContentLoaded", () => {
    // Hide video placeholder once image loads
    const videoImg = document.getElementById("video-img");
    const placeholder = document.getElementById("video-placeholder");
    
    videoImg.onload = () => {
        placeholder.style.display = "none";
    };

    // Start polling loops
    startPolling();
});

function handleVideoError() {
    const videoImg = document.getElementById("video-img");
    const placeholder = document.getElementById("video-placeholder");
    videoImg.style.display = "none";
    placeholder.style.display = "flex";
}

// ── Polling Loops ──────────────────────────────────────────────────────────

function startPolling() {
    // Poll Driver Monitoring status (every 100ms for responsiveness)
    setInterval(pollDriverStatus, 150);
    // Poll OBD status (every 1 second)
    setInterval(pollOBDStatus, 1000);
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

// ── UI Update Methods ───────────────────────────────────────────────────────

function updateConnectionStatus(isConnected, message) {
    const dot = document.getElementById("connection-dot");
    const txt = document.getElementById("connection-text");
    
    if (isConnected) {
        dot.className = "pulse-dot connected";
        txt.textContent = message;
    } else {
        dot.className = "pulse-dot disconnected";
        txt.textContent = message;
    }
}

function updateDriverUI(data) {
    // Check if face detected
    if (!data.face_detected) {
        resetDriverUI();
        document.getElementById("camera-badge").textContent = "NO FACE DETECTED";
        document.getElementById("camera-badge").style.borderColor = "var(--accent-yellow)";
        document.getElementById("camera-badge").style.color = "var(--accent-yellow)";
        return;
    }

    document.getElementById("camera-badge").textContent = "WEBCAM ACTIVE";
    document.getElementById("camera-badge").style.borderColor = "var(--accent-cyan)";
    document.getElementById("camera-badge").style.color = "var(--accent-cyan)";

    // Update gauges
    setGaugeValue("gauge-fatigue", "val-fatigue", data.fatigue_score);
    setGaugeValue("gauge-distract", "val-distract", data.distraction_score);

    // Raw signals
    const raw = data.raw_signals;
    document.getElementById("sig-ear").textContent = raw.ear;
    document.getElementById("sig-closure").textContent = `${raw.eye_closure_duration_sec.toFixed(1)}s`;
    document.getElementById("sig-blink").textContent = `${raw.blink_rate_per_min} bpm`;
    document.getElementById("sig-yawn").textContent = `${raw.yawn_count_last_60s}`;

    // Head pose
    document.getElementById("pose-pitch").textContent = `${Math.round(raw.head_pose.pitch_deg)}°`;
    document.getElementById("pose-yaw").textContent = `${Math.round(raw.head_pose.yaw_deg)}°`;
    document.getElementById("pose-roll").textContent = `${Math.round(raw.head_pose.roll_deg)}°`;

    // Alert handling (Microsleep or Phone Use)
    const isMicrosleep = raw.eye_closure_duration_sec >= 2.0;
    const isPhoneUse = data.behavior_category === "phone_use";
    const isCritical = isMicrosleep || isPhoneUse || data.fatigue_score > 60 || data.distraction_score > 60;

    const overlay = document.getElementById("alarm-overlay");
    if (isCritical) {
        overlay.classList.add("active");
        triggerAudioWarning(true);
    } else {
        overlay.classList.remove("active");
        triggerAudioWarning(false);
    }

    // Update context risk score locally for immediate responsiveness
    updateFusedRisk(data.fatigue_score, data.distraction_score, isPhoneUse);
}

function updateOBDUI(data) {
    document.getElementById("obd-scenario-lbl").textContent = `SCENARIO: ${data.scenario.toUpperCase()}`;
    
    // Highlight based on scenario status
    const scenBadge = document.getElementById("obd-scenario-lbl");
    if (data.scenario === "critical") {
        scenBadge.style.color = "var(--accent-red)";
    } else if (data.scenario === "degraded") {
        scenBadge.style.color = "var(--accent-yellow)";
    } else {
        scenBadge.style.color = "var(--accent-green)";
    }

    document.getElementById("obd-speed").textContent = Math.round(data.obd.speed_kmh);
    document.getElementById("obd-rpm").textContent = data.obd.rpm;
    document.getElementById("obd-battery").textContent = data.obd.battery_voltage.toFixed(2);
    document.getElementById("obd-coolant").textContent = Math.round(data.obd.coolant_temp_c);
    document.getElementById("obd-brakes").textContent = data.health.brake;
    document.getElementById("obd-tires").textContent = data.health.tire;

    // Jatin's Road hazard mock updates based on scenarios
    updateHazardUI(data.scenario);
}

function updateHazardUI(scenario) {
    const box = document.getElementById("hazard-box");
    const icon = document.getElementById("hazard-icon");
    const title = document.getElementById("hazard-title");
    const desc = document.getElementById("hazard-desc");

    if (scenario === "critical") {
        box.className = "hazard-indicator warning";
        icon.textContent = "⚠";
        title.textContent = "Wet Road & Potholes Detected";
        desc.textContent = "Distance: 15 meters away. Reduce speed!";
    } else if (scenario === "degraded") {
        box.className = "hazard-indicator warning";
        icon.textContent = "⚠";
        title.textContent = "Sharp Curve Ahead";
        desc.textContent = "Distance: 45 meters away.";
    } else {
        box.className = "hazard-indicator";
        icon.textContent = "✔";
        title.textContent = "No Hazards Detected";
        desc.textContent = "Road conditions appear optimal.";
    }
}

function updateFusedRisk(fatigue, distraction, phoneUse) {
    const scoreCircle = document.querySelector(".fusion-score-circle");
    const valEl = document.getElementById("fusion-risk-val");
    const titleEl = document.getElementById("fusion-alert-title");
    const recsEl = document.getElementById("fusion-recs");

    let score = Math.max(fatigue, distraction);
    if (phoneUse) score = Math.max(score, 90);

    valEl.textContent = score;

    if (score >= 70) {
        scoreCircle.style.borderColor = "var(--accent-red)";
        scoreCircle.style.boxShadow = "0 0 15px var(--accent-red-glow)";
        titleEl.textContent = "CRITICAL RISK STATUS";
        recsEl.textContent = "Action: Stop driving immediately and pull over.";
    } else if (score >= 40) {
        scoreCircle.style.borderColor = "var(--accent-yellow)";
        scoreCircle.style.boxShadow = "0 0 15px var(--accent-yellow-glow)";
        titleEl.textContent = "MODERATE RISK WARNING";
        recsEl.textContent = "Action: Reduce speed, keep focus on the road.";
    } else {
        scoreCircle.style.borderColor = "var(--accent-green)";
        scoreCircle.style.boxShadow = "0 0 15px var(--accent-green-glow)";
        titleEl.textContent = "System Status Nominal";
        recsEl.textContent = "Driver is attentive and vehicle is healthy.";
    }
}

// ── Resets / Error Handling ────────────────────────────────────────────────

function resetDriverUI() {
    setGaugeValue("gauge-fatigue", "val-fatigue", 0);
    setGaugeValue("gauge-distract", "val-distract", 0);
    document.getElementById("sig-ear").textContent = "--";
    document.getElementById("sig-closure").textContent = "-- s";
    document.getElementById("sig-blink").textContent = "-- bpm";
    document.getElementById("sig-yawn").textContent = "--";
    document.getElementById("pose-pitch").textContent = "--";
    document.getElementById("pose-yaw").textContent = "--";
    document.getElementById("pose-roll").textContent = "--";
    document.getElementById("alarm-overlay").classList.remove("active");
    triggerAudioWarning(false);
}

function resetOBDUI() {
    document.getElementById("obd-scenario-lbl").textContent = "SCENARIO: OFFLINE";
    document.getElementById("obd-scenario-lbl").style.color = "var(--text-muted)";
    document.getElementById("obd-speed").textContent = "--";
    document.getElementById("obd-rpm").textContent = "--";
    document.getElementById("obd-battery").textContent = "--";
    document.getElementById("obd-coolant").textContent = "--";
    document.getElementById("obd-brakes").textContent = "--";
    document.getElementById("obd-tires").textContent = "--";
    updateHazardUI("normal");
}

// ── SVG Gauge Helper ────────────────────────────────────────────────────────

function setGaugeValue(gaugeId, labelId, value) {
    const circle = document.getElementById(gaugeId);
    const label = document.getElementById(labelId);
    
    // Circ = 2 * pi * r = 263.89 => round to 264
    const circumference = 264;
    const cleanVal = Math.max(0, Math.min(100, value));
    const offset = circumference - (cleanVal / 100) * circumference;
    
    circle.style.strokeDashoffset = offset;
    label.textContent = value === -1 ? "--" : cleanVal;

    // Apply color ranges
    if (cleanVal >= 70) {
        circle.style.stroke = "var(--accent-red)";
    } else if (cleanVal >= 40) {
        circle.style.stroke = "var(--accent-yellow)";
    } else {
        circle.style.stroke = "var(--accent-green)";
    }
}

// ── Control Handlers ───────────────────────────────────────────────────────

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
            if (activePhoneSimulation) {
                btn.classList.add("active");
                txt.textContent = "ON";
            } else {
                btn.classList.remove("active");
                txt.textContent = "OFF";
            }
        }
    } catch (err) {
        console.error("Failed to send phone simulation toggle", err);
    }
}

async function setOBDScenario(scenario) {
    // Reset classes
    document.querySelectorAll(".btn-scen").forEach(b => b.classList.remove("active"));
    
    try {
        const res = await fetch(`${API_OBD}/obd/scenario`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ scenario: scenario })
        });
        if (res.ok) {
            document.getElementById(`scen-${scenario}`).classList.add("active");
        }
    } catch (err) {
        console.error("Failed to set OBD scenario", err);
    }
}

// ── Web Audio Beep Alarm Generator ──────────────────────────────────────────

function triggerAudioWarning(enable) {
    if (enable) {
        if (beepInterval) return; // already beeping
        
        // Initialize AudioContext if not done yet (requires interaction first)
        if (!audioContext) {
            audioContext = new (window.AudioContext || window.webkitAudioContext)();
        }

        // Start a pulsing alarm
        beepInterval = setInterval(() => {
            playBeep(880, 0.15); // play an 880Hz beep for 150ms
        }, 600);
    } else {
        if (beepInterval) {
            clearInterval(beepInterval);
            beepInterval = null;
        }
    }
}

function playBeep(frequency, duration) {
    if (!audioContext) return;
    try {
        const osc = audioContext.createOscillator();
        const gainNode = audioContext.createGain();

        osc.connect(gainNode);
        gainNode.connect(audioContext.destination);

        osc.type = "sine";
        osc.frequency.value = frequency;

        // Fade out slightly at the end to avoid harsh clicks
        gainNode.gain.setValueAtTime(0.3, audioContext.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + duration);

        osc.start();
        osc.stop(audioContext.currentTime + duration);
    } catch (e) {
        console.warn("Audio Context playback error:", e);
    }
}
