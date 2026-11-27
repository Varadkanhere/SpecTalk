const state = {
  sessionId: null,
  session: null,
  messages: [],
  ttsEnabled: true,
  isSending: false,
  isListening: false,
  manualStop: false,
  recognition: null,
  capturedTranscript: "",
  preferredVoice: null,
};

const el = {
  sessionList: document.getElementById("session-list"),
  newSessionBtn: document.getElementById("new-session-btn"),
  sessionTitle: document.getElementById("session-title"),
  sessionStatusPill: document.getElementById("session-status-pill"),
  topBarControls: document.getElementById("top-bar-controls"),
  modeTextBtn: document.getElementById("mode-text-btn"),
  modeVoiceBtn: document.getElementById("mode-voice-btn"),
  ttsToggleBtn: document.getElementById("tts-toggle-btn"),
  generateSpecBtn: document.getElementById("generate-spec-btn"),
  viewSpecBtn: document.getElementById("view-spec-btn"),
  welcomeScreen: document.getElementById("welcome-screen"),
  chatScreen: document.getElementById("chat-screen"),
  startTextBtn: document.getElementById("start-text-btn"),
  startVoiceBtn: document.getElementById("start-voice-btn"),
  speechSupportNote: document.getElementById("speech-support-note"),
  messagesContainer: document.getElementById("messages-container"),
  voiceControls: document.getElementById("voice-controls"),
  micBtn: document.getElementById("mic-btn"),
  micBtnLabel: document.getElementById("mic-btn-label"),
  voiceSendBtn: document.getElementById("voice-send-btn"),
  voiceCancelBtn: document.getElementById("voice-cancel-btn"),
  voiceStatus: document.getElementById("voice-status"),
  interimTranscript: document.getElementById("interim-transcript"),
  chatForm: document.getElementById("chat-form"),
  messageInput: document.getElementById("message-input"),
  sendBtn: document.getElementById("send-btn"),
  checklistProgressText: document.getElementById("checklist-progress-text"),
  checklistProgressBar: document.getElementById("checklist-progress-bar"),
  checklistItems: document.getElementById("checklist-items"),
  readyBanner: document.getElementById("ready-banner"),
  specModal: document.getElementById("spec-modal"),
  specModalTitle: document.getElementById("spec-modal-title"),
  specModalBody: document.getElementById("spec-modal-body"),
  downloadMdBtn: document.getElementById("download-md-btn"),
  downloadPdfBtn: document.getElementById("download-pdf-btn"),
  regenerateSpecBtn: document.getElementById("regenerate-spec-btn"),
  closeModalBtn: document.getElementById("close-modal-btn"),
};

const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;

// Pick a sweet, soft, natural-sounding voice (prioritizing neural/online voices)
function pickBestVoice() {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;

  const preferredPatterns = [
    /Microsoft Aria Online.*Natural/i,
    /Microsoft Jenny Online.*Natural/i,
    /Microsoft Ava Online.*Natural/i,
    /Microsoft Emma Online.*Natural/i,
    /Natural.*English/i,
    /Google US English/i,
    /Samantha/i,
    /Microsoft Zira/i,
  ];

  for (const pattern of preferredPatterns) {
    const match = voices.find((v) => pattern.test(v.name));
    if (match) return match;
  }
  return voices.find((v) => /^en[-_]/i.test(v.lang)) || voices[0];
}

if ("speechSynthesis" in window) {
  state.preferredVoice = pickBestVoice();
  window.speechSynthesis.onvoiceschanged = () => {
    state.preferredVoice = pickBestVoice();
  };
}

function checkSpeechSupport() {
  if (!SpeechRecognitionAPI) {
    el.speechSupportNote.textContent =
      "Note: Your browser does not support Web Speech recognition (use Chrome or Edge for Voice mode). Text mode works everywhere.";
  } else {
    el.speechSupportNote.textContent =
      "Voice mode uses your browser's built-in Web Speech API (best in Chrome or Edge).";
  }
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

function stopSpeaking() {
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

function speakText(text) {
  if (!state.session || state.session.mode !== "voice" || !state.ttsEnabled) return;
  if (!("speechSynthesis" in window)) return;
  if (state.isListening) return;

  stopSpeaking();
  const utterance = new SpeechSynthesisUtterance(text);
  if (!state.preferredVoice) {
    state.preferredVoice = pickBestVoice();
  }
  if (state.preferredVoice) {
    utterance.voice = state.preferredVoice;
  }
  utterance.rate = 1.12;
  utterance.pitch = 1.04;
  utterance.volume = 0.95;

  utterance.onstart = () => {
    el.voiceStatus.textContent = "Speaking...";
  };
  utterance.onend = () => {
    if (!state.isListening) {
      el.voiceStatus.textContent = 'Click "Start Speaking" when you\'re ready.';
    }
  };
  window.speechSynthesis.speak(utterance);
}

function updateVoiceUI() {
  const hasDraft = Boolean(state.capturedTranscript.trim());
  el.micBtn.classList.toggle("listening", state.isListening);
  el.micBtnLabel.textContent = state.isListening ? "Pause / Stop Mic" : "Start Speaking";
  el.voiceSendBtn.classList.toggle("hidden", !hasDraft);
  el.voiceCancelBtn.classList.toggle("hidden", !hasDraft && !state.isListening);
}

function stopListening(clearDraft = false) {
  state.manualStop = true;
  state.isListening = false;
  if (state.recognition) {
    try {
      state.recognition.stop();
    } catch (_) {}
  }
  if (clearDraft) {
    state.capturedTranscript = "";
    el.interimTranscript.textContent = "";
    el.interimTranscript.classList.add("hidden");
  }
  updateVoiceUI();
  el.voiceStatus.textContent = state.capturedTranscript.trim()
    ? 'Review your transcript below and click "Send Answer", or click "Start Speaking" to add more.'
    : 'Click "Start Speaking" when you\'re ready — take your time, I won\'t interrupt.';
}

function startListening() {
  if (!SpeechRecognitionAPI) {
    alert("Speech recognition is not supported in this browser. Please use Chrome or Edge, or switch to Text mode.");
    return;
  }
  if (state.isListening) {
    stopListening(false);
    return;
  }

  stopSpeaking();
  state.manualStop = false;
  state.isListening = true;
  updateVoiceUI();

  const launchRecognition = () => {
    if (!state.isListening || state.manualStop) return;

    const recognition = new SpeechRecognitionAPI();
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onstart = () => {
      el.voiceStatus.textContent = 'Listening continuously... take your time, click "Send Answer" when finished.';
      el.interimTranscript.classList.remove("hidden");
    };

    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          state.capturedTranscript = (state.capturedTranscript + " " + chunk).trim();
        } else {
          interim += chunk;
        }
      }
      const preview = (state.capturedTranscript + (interim ? " " + interim : "")).trim();
      el.interimTranscript.textContent = preview;
      el.interimTranscript.classList.toggle("hidden", !preview);
      updateVoiceUI();
    };

    recognition.onerror = (event) => {
      if (event.error === "no-speech" && state.isListening && !state.manualStop) {
        // Ignore silence timeout; keep listening without cutting the user off
        return;
      }
      el.voiceStatus.textContent = `Mic error: ${event.error}.`;
      stopListening(false);
    };

    recognition.onend = () => {
      // Browser may end recognition after ~60s or a long pause; auto-resume unless user clicked Stop
      if (state.isListening && !state.manualStop) {
        launchRecognition();
      }
    };

    state.recognition = recognition;
    recognition.start();
  };

  launchRecognition();
}

function submitVoiceTranscript() {
  const text = state.capturedTranscript.trim();
  stopListening(true);
  if (text) {
    sendMessage(text);
  }
}

function renderSessions(sessions) {
  el.sessionList.innerHTML = "";
  if (!sessions.length) {
    const empty = document.createElement("li");
    empty.className = "session-item-meta";
    empty.textContent = "No sessions yet.";
    el.sessionList.appendChild(empty);
    return;
  }

  for (const s of sessions) {
    const li = document.createElement("li");
    li.className = `session-item ${s.id === state.sessionId ? "active" : ""}`;

    const info = document.createElement("div");
    info.className = "session-item-info";
    info.innerHTML = `
      <div class="session-item-title">${escapeHtml(s.title)}</div>
      <div class="session-item-meta">${s.mode.toUpperCase()} · ${s.status.replaceAll("_", " ")}</div>
    `;
    info.onclick = () => loadSession(s.id);

    const del = document.createElement("button");
    del.className = "session-delete-btn";
    del.textContent = "✕";
    del.title = "Delete session";
    del.onclick = async (e) => {
      e.stopPropagation();
      await apiFetch(`/api/sessions/${s.id}`, { method: "DELETE" });
      if (state.sessionId === s.id) {
        showWelcome();
      }
      refreshSessions();
    };

    li.appendChild(info);
    li.appendChild(del);
    el.sessionList.appendChild(li);
  }
}

async function refreshSessions() {
  const data = await apiFetch("/api/sessions");
  renderSessions(data.sessions);
}

function showWelcome() {
  stopSpeaking();
  stopListening(true);
  state.sessionId = null;
  state.session = null;
  state.messages = [];
  el.sessionTitle.textContent = "Welcome to SpecTalk";
  el.sessionStatusPill.classList.add("hidden");
  el.topBarControls.classList.add("hidden");
  el.chatScreen.classList.add("hidden");
  el.welcomeScreen.classList.remove("hidden");
  renderChecklist(null);
}

function renderMessages(messages) {
  el.messagesContainer.innerHTML = "";
  for (const m of messages) {
    const div = document.createElement("div");
    div.className = `message message-${m.role}`;
    div.textContent = m.content;
    if (m.role === "assistant" && m.model_used && m.model_used !== "system") {
      const meta = document.createElement("div");
      meta.className = "message-meta";
      meta.textContent = `via ${m.model_used}`;
      div.appendChild(meta);
    }
    el.messagesContainer.appendChild(div);
  }
  el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
}

function renderChecklist(checklist) {
  el.checklistItems.innerHTML = "";
  if (!checklist) {
    el.checklistProgressText.textContent = "0 / 6";
    el.checklistProgressBar.style.width = "0%";
    el.readyBanner.classList.add("hidden");
    return;
  }

  const entries = Object.values(checklist);
  const completedCount = entries.filter((item) => item.status === "complete").length;
  el.checklistProgressText.textContent = `${completedCount} / ${entries.length}`;
  el.checklistProgressBar.style.width = `${Math.round((completedCount / entries.length) * 100)}%`;

  for (const item of entries) {
    const li = document.createElement("li");
    li.className = "checklist-card";
    const statusLabel = item.status.replaceAll("_", " ");
    li.innerHTML = `
      <div class="checklist-card-top">
        <span class="checklist-card-title">${escapeHtml(item.label)}</span>
        <span class="status-tag status-${item.status}">${escapeHtml(statusLabel)}</span>
      </div>
      <div class="checklist-summary">${escapeHtml(item.summary || "Not discussed yet.")}</div>
      ${item.notes ? `<div class="checklist-notes">Clarify: ${escapeHtml(item.notes)}</div>` : ""}
    `;
    el.checklistItems.appendChild(li);
  }

  if (completedCount === entries.length) {
    el.readyBanner.classList.remove("hidden");
  } else {
    el.readyBanner.classList.add("hidden");
  }
}

function syncUI() {
  const s = state.session;
  if (!s) return;

  el.welcomeScreen.classList.add("hidden");
  el.chatScreen.classList.remove("hidden");
  el.topBarControls.classList.remove("hidden");
  el.sessionStatusPill.classList.remove("hidden");

  el.sessionTitle.textContent = s.title;
  el.sessionStatusPill.textContent = s.status.replaceAll("_", " ");
  el.sessionStatusPill.className = `pill ${
    s.status === "ready_for_spec" || s.status === "completed" ? "pill-ready" : "pill-neutral"
  }`;

  el.modeTextBtn.classList.toggle("active", s.mode === "text");
  el.modeVoiceBtn.classList.toggle("active", s.mode === "voice");
  el.voiceControls.classList.toggle("hidden", s.mode !== "voice");
  el.ttsToggleBtn.classList.toggle("hidden", s.mode !== "voice");
  el.ttsToggleBtn.textContent = state.ttsEnabled ? "Voice On" : "Muted";

  const hasUserMsg = state.messages.some((m) => m.role === "user");
  el.generateSpecBtn.disabled = !hasUserMsg;
  el.viewSpecBtn.classList.toggle("hidden", !s.spec);

  renderMessages(state.messages);
  renderChecklist(s.checklist);
  updateVoiceUI();
}

async function startSession(mode) {
  const data = await apiFetch("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ mode }),
  });
  state.sessionId = data.session.id;
  state.session = data.session;
  state.messages = data.messages;
  syncUI();
  refreshSessions();
  if (mode === "voice" && state.messages.length) {
    speakText(state.messages[0].content);
  }
}

async function loadSession(sessionId) {
  stopSpeaking();
  stopListening(true);
  const data = await apiFetch(`/api/sessions/${sessionId}`);
  state.sessionId = data.session.id;
  state.session = data.session;
  state.messages = data.messages;
  syncUI();
  refreshSessions();
}

async function switchMode(mode) {
  if (!state.sessionId || state.session.mode === mode) return;
  stopSpeaking();
  stopListening(true);
  const data = await apiFetch(`/api/sessions/${state.sessionId}/mode`, {
    method: "PATCH",
    body: JSON.stringify({ mode }),
  });
  state.session = data.session;
  syncUI();
  refreshSessions();
}

async function sendMessage(text) {
  if (!state.sessionId || state.isSending || !text.trim()) return;
  state.isSending = true;
  el.sendBtn.disabled = true;

  state.messages.push({ role: "user", content: text.trim() });
  renderMessages(state.messages);
  const typing = document.createElement("div");
  typing.className = "message message-assistant";
  typing.textContent = "Thinking...";
  el.messagesContainer.appendChild(typing);
  el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;

  try {
    const data = await apiFetch(`/api/sessions/${state.sessionId}/messages`, {
      method: "POST",
      body: JSON.stringify({ content: text.trim() }),
    });
    state.session = data.session;
    state.messages[state.messages.length - 1] = data.user_message;
    state.messages.push(data.assistant_message);
    syncUI();
    refreshSessions();
    speakText(data.assistant_message.content);
  } catch (err) {
    typing.textContent = `Error: ${err.message}`;
  } finally {
    state.isSending = false;
    el.sendBtn.disabled = false;
  }
}

async function generateAndShowSpec() {
  if (!state.sessionId) return;
  el.generateSpecBtn.disabled = true;
  el.generateSpecBtn.textContent = "Generating...";
  try {
    const data = await apiFetch(`/api/sessions/${state.sessionId}/spec`, { method: "POST" });
    state.session = data.session;
    syncUI();
    refreshSessions();
    openSpecModal(data.spec);
  } catch (err) {
    alert(`Failed to generate spec: ${err.message}`);
  } finally {
    el.generateSpecBtn.disabled = false;
    el.generateSpecBtn.textContent = "Generate Spec";
  }
}

function openSpecModal(spec) {
  if (!spec) return;
  el.specModalTitle.textContent = spec.project_title || "Software Requirements Specification";
  const rolesHtml = (spec.user_roles || [])
    .map(
      (r) =>
        `<li><strong>${escapeHtml(r.role)}</strong>: ${escapeHtml(r.description)} <em>(${escapeHtml(
          (r.permissions || []).join(", ")
        )})</em></li>`
    )
    .join("");

  const featuresHtml = (spec.feature_list || [])
    .map(
      (f) =>
        `<tr><td>${escapeHtml(f.name)}</td><td>${escapeHtml(f.priority)}</td><td>${escapeHtml(
          f.description
        )}</td></tr>`
    )
    .join("");

  const dataHtml = (spec.data_fields || [])
    .map(
      (d) =>
        `<li><strong>${escapeHtml(d.entity)}</strong>: <code>${escapeHtml(
          (d.fields || []).join(", ")
        )}</code>${d.notes ? ` — ${escapeHtml(d.notes)}` : ""}</li>`
    )
    .join("");

  const integrationsHtml = (spec.integrations || [])
    .map((i) => `<li><strong>${escapeHtml(i.name)}</strong>: ${escapeHtml(i.purpose)}</li>`)
    .join("");

  const tb = spec.timeline_and_budget || {};
  const prio = spec.priorities || {};
  const mvpHtml = (prio.mvp_scope || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");
  const p2Html = (prio.phase_2 || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");
  const oqHtml = (spec.open_questions || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");

  el.specModalBody.innerHTML = `
    <div class="spec-section">
      <h3>Summary</h3>
      <p>${escapeHtml(spec.summary || "Not provided.")}</p>
    </div>
    <div class="spec-section">
      <h3>User Roles & Permissions</h3>
      <ul>${rolesHtml || "<li>None specified.</li>"}</ul>
    </div>
    <div class="spec-section">
      <h3>Feature List</h3>
      <table class="spec-table">
        <thead><tr><th>Feature</th><th>Priority</th><th>Description</th></tr></thead>
        <tbody>${featuresHtml || "<tr><td colspan='3'>None specified.</td></tr>"}</tbody>
      </table>
    </div>
    <div class="spec-section">
      <h3>Data Model & Fields</h3>
      <ul>${dataHtml || "<li>None specified.</li>"}</ul>
    </div>
    <div class="spec-section">
      <h3>Integrations</h3>
      <ul>${integrationsHtml || "<li>None specified.</li>"}</ul>
    </div>
    <div class="spec-section">
      <h3>Timeline & Budget</h3>
      <ul>
        <li><strong>Deadline:</strong> ${escapeHtml(tb.deadline || "Not specified")}</li>
        <li><strong>Budget:</strong> ${escapeHtml(tb.budget || "Not specified")}</li>
        ${tb.constraints ? `<li><strong>Constraints:</strong> ${escapeHtml(tb.constraints)}</li>` : ""}
      </ul>
    </div>
    <div class="spec-section">
      <h3>Priorities</h3>
      <p><strong>MVP (Phase 1)</strong></p>
      <ul>${mvpHtml || "<li>Not defined.</li>"}</ul>
      <p style="margin-top:8px;"><strong>Phase 2 / Later</strong></p>
      <ul>${p2Html || "<li>None listed.</li>"}</ul>
    </div>
    <div class="spec-section">
      <h3>Open Questions</h3>
      <ul>${oqHtml || "<li>No open questions remaining.</li>"}</ul>
    </div>
  `;

  el.specModal.classList.remove("hidden");
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// Event Listeners
el.newSessionBtn.addEventListener("click", showWelcome);
el.startTextBtn.addEventListener("click", () => startSession("text"));
el.startVoiceBtn.addEventListener("click", () => startSession("voice"));
el.modeTextBtn.addEventListener("click", () => switchMode("text"));
el.modeVoiceBtn.addEventListener("click", () => switchMode("voice"));
el.micBtn.addEventListener("click", startListening);
el.voiceSendBtn.addEventListener("click", submitVoiceTranscript);
el.voiceCancelBtn.addEventListener("click", () => stopListening(true));

el.ttsToggleBtn.addEventListener("click", () => {
  state.ttsEnabled = !state.ttsEnabled;
  if (!state.ttsEnabled) stopSpeaking();
  el.ttsToggleBtn.textContent = state.ttsEnabled ? "Voice On" : "Muted";
});

el.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const val = el.messageInput.value.trim();
  if (!val) return;
  el.messageInput.value = "";
  sendMessage(val);
});

el.messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    el.chatForm.requestSubmit();
  }
});

el.generateSpecBtn.addEventListener("click", generateAndShowSpec);
el.viewSpecBtn.addEventListener("click", () => openSpecModal(state.session?.spec));
el.regenerateSpecBtn.addEventListener("click", generateAndShowSpec);
el.closeModalBtn.addEventListener("click", () => el.specModal.classList.add("hidden"));
el.downloadMdBtn.addEventListener("click", () => {
  if (state.sessionId) window.location.href = `/api/sessions/${state.sessionId}/export/markdown`;
});
el.downloadPdfBtn.addEventListener("click", () => {
  if (state.sessionId) window.location.href = `/api/sessions/${state.sessionId}/export/pdf`;
});

// Init
checkSpeechSupport();
refreshSessions();
