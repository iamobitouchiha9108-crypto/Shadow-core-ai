(() => {
  "use strict";

  const state = {
    csrf: "",
    authenticated: false,
    ownerConfigured: false,
    uiMode: (["matrix", "hud"].includes(localStorage.getItem("shadow_ui_mode")) ? localStorage.getItem("shadow_ui_mode") : "matrix"),
    activeView: "deck",
    activeChatId: null,
    activeCommId: null,
    attachment: null,
    languages: [],
    termHistory: [],
    termHistIdx: -1,
    netHistory: Array(28).fill(0),
    overview: null,
    defence: null,
    voice: {
      recognition: null,
      listening: false,
      speaking: false,
      continuous: false,
      voices: [],
    },
  };

  // ---------- Helpers ----------
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

  function fmtBytes(b) {
    if (b == null || Number.isNaN(b)) return "N/A";
    const gb = b / (1024 ** 3);
    if (gb >= 1) return gb.toFixed(1) + " GB";
    return (b / (1024 ** 2)).toFixed(1) + " MB";
  }

  function toast(msg, kind = "info") {
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = msg;
    $("toast-container").appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  async function api(path, method = "GET", body = null) {
    const opts = { method, headers: {}, credentials: "same-origin", cache: "no-store" };
    if (method !== "GET" && body !== null) {
      opts.headers["Content-Type"] = "application/json";
      if (state.csrf) opts.headers["X-CSRF-Token"] = state.csrf;
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch { data = {}; }
    if (!res.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  // ---------- Single Persistent Terminal Switcher (MATRIX or BLUE HUD) ----------
  function setUiMode(mode, navigateToDeck = false) {
    if (!["matrix", "hud"].includes(mode)) mode = "matrix";
    state.uiMode = mode;
    localStorage.setItem("shadow_ui_mode", mode);
    document.body.classList.remove("ui-matrix", "ui-hud", "ui-dual");
    document.body.classList.add(`ui-${mode}`);
    document.querySelectorAll(".mode-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.uiMode === mode);
    });
    if (state.authenticated && navigateToDeck) {
      api("/api/settings", "POST", { default_ui_mode: mode }).catch(() => {});
    }
    if (navigateToDeck && state.activeView !== "deck") {
      switchView("deck");
    }
  }

  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.view === viewName));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
    $("sidebar").classList.remove("open");

    if (viewName === "chat") loadConversations();
    if (viewName === "voice") loadVoiceStatus();
    if (viewName === "comms") loadComms();
    if (viewName === "devices") { loadDevices(); loadFiles(""); loadPermissions(); }
    if (viewName === "modules") loadModules();
    if (viewName === "train") { loadMemories(); loadTrain(); loadMasterPrompt(); }
    if (viewName === "security") { refreshDefence(); loadAuditConfig(); }
    if (viewName === "errors") loadErrors();
    if (viewName === "owner") loadOwnerPanel();
  }

  // ---------- Live Animations (Matrix Rain, 3D Globe, Net Sparkline, Blue HUD, Voice Wave) ----------
  function startMatrixRain() {
    const canvas = $("matrix-rain-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const chars = "01アイウエオカキクケコSHADOWCORE";
    let drops = [];
    const resize = () => {
      canvas.width = canvas.parentElement.clientWidth || 500;
      canvas.height = canvas.parentElement.clientHeight || 520;
      const cols = Math.floor(canvas.width / 14);
      drops = Array(Math.max(10, cols)).fill(1);
    };
    resize();
    window.addEventListener("resize", resize);

    setInterval(() => {
      if (state.uiMode === "hud" || state.activeView !== "deck") return;
      ctx.fillStyle = "rgba(2, 6, 4, 0.08)";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#00ff88";
      ctx.font = "12px monospace";
      for (let i = 0; i < drops.length; i++) {
        const ch = chars[Math.floor(Math.random() * chars.length)];
        ctx.fillText(ch, i * 14, drops[i] * 14);
        if (drops[i] * 14 > canvas.height && Math.random() > 0.975) drops[i] = 0;
        drops[i]++;
      }
    }, 65);
  }

  function startDigitalGlobe() {
    const canvas = $("matrix-globe-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let angle = 0;
    const draw = () => {
      if (state.uiMode !== "hud" && state.activeView === "deck") {
        const w = canvas.width, h = canvas.height;
        const cx = w / 2, cy = h / 2, r = Math.min(w, h) * 0.42;
        ctx.clearRect(0, 0, w, h);

        // Outer ring
        ctx.strokeStyle = "rgba(0, 255, 136, 0.55)";
        ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();

        // Latitude rings
        for (let lat = -60; lat <= 60; lat += 30) {
          const lr = Math.cos((lat * Math.PI) / 180) * r;
          const ly = cy + Math.sin((lat * Math.PI) / 180) * r;
          ctx.strokeStyle = "rgba(0, 255, 136, 0.25)";
          ctx.beginPath(); ctx.ellipse(cx, ly, lr, lr * 0.22, 0, 0, Math.PI * 2); ctx.stroke();
        }
        // Longitude ellipses rotating
        for (let i = 0; i < 6; i++) {
          const a = angle + (i * Math.PI) / 6;
          ctx.strokeStyle = "rgba(0, 255, 136, 0.35)";
          ctx.beginPath();
          ctx.ellipse(cx, cy, Math.abs(Math.cos(a)) * r, r, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
        // Glowing node marker
        const nx = cx + Math.sin(angle * 1.3) * r * 0.6;
        const ny = cy - r * 0.18;
        ctx.fillStyle = "#00ff88";
        ctx.beginPath(); ctx.arc(nx, ny, 3.5, 0, Math.PI * 2); ctx.fill();
        angle += 0.012;
      }
      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  }

  function drawNetChart() {
    const canvas = $("matrix-net-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    const maxVal = Math.max(5, ...state.netHistory);
    const step = w / state.netHistory.length;
    ctx.fillStyle = "rgba(0, 255, 136, 0.72)";
    state.netHistory.forEach((v, i) => {
      const barH = Math.max(2, (v / maxVal) * (h - 8));
      ctx.fillRect(i * step + 1, h - barH - 2, step - 3, barH);
    });
  }

  function startBlueHudCanvas() {
    const canvas = $("blue-hud-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let t = 0;
    const draw = () => {
      if (state.uiMode !== "matrix" && state.activeView === "deck") {
        const w = canvas.width, h = canvas.height;
        const cx = w / 2, cy = h / 2;
        ctx.clearRect(0, 0, w, h);
        const locked = Boolean(state.overview?.owner?.security_locked);
        const primary = locked ? "#ff5d73" : "#00e5ff";
        const secondary = locked ? "#ff99a8" : "#1e90ff";
        const pulse = (state.voice.listening || state.voice.speaking) ? Math.sin(t * 7) * 5 : Math.sin(t * 2) * 2;

        // Outer ticks
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(t * 0.25);
        for (let i = 0; i < 36; i++) {
          ctx.rotate((Math.PI * 2) / 36);
          ctx.strokeStyle = i % 3 === 0 ? primary : "rgba(30, 144, 255, 0.35)";
          ctx.lineWidth = i % 3 === 0 ? 2 : 1;
          ctx.beginPath(); ctx.moveTo(106, 0); ctx.lineTo(116, 0); ctx.stroke();
        }
        ctx.restore();

        // Rotating arc rings
        const rings = [
          { r: 94, speed: 0.7, width: 3, span: 1.9, col: primary },
          { r: 78, speed: -0.9, width: 4, span: 2.3, col: secondary },
          { r: 62 + pulse * 0.5, speed: 1.3, width: 2, span: 3.1, col: primary },
        ];
        rings.forEach((rg) => {
          ctx.strokeStyle = rg.col;
          ctx.lineWidth = rg.width;
          ctx.beginPath();
          ctx.arc(cx, cy, rg.r, t * rg.speed, t * rg.speed + rg.span);
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(cx, cy, rg.r, t * rg.speed + Math.PI, t * rg.speed + Math.PI + rg.span * 0.55);
          ctx.stroke();
        });

        // Core circle
        const grad = ctx.createRadialGradient(cx, cy, 4, cx, cy, 46 + pulse);
        grad.addColorStop(0, locked ? "rgba(255,93,115,0.45)" : "rgba(0,229,255,0.45)");
        grad.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = grad;
        ctx.beginPath(); ctx.arc(cx, cy, 46 + pulse, 0, Math.PI * 2); ctx.fill();

        ctx.fillStyle = "#e8fcff";
        ctx.font = "700 13px monospace";
        ctx.textAlign = "center";
        ctx.fillText(locked ? "LOCKED" : "SHADOW", cx, cy + 4);
        t += 0.02;
      }
      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  }

  function startVoiceWave() {
    const canvas = $("voice-wave-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let phase = 0;
    const draw = () => {
      if (state.activeView === "voice") {
        const w = canvas.width, h = canvas.height;
        ctx.clearRect(0, 0, w, h);
        const active = state.voice.listening || state.voice.speaking;
        const amp = active ? 28 : 4;
        ctx.strokeStyle = state.voice.listening ? "#00ff88" : (state.voice.speaking ? "#00e5ff" : "#1f5378");
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        for (let x = 0; x < w; x++) {
          const y = h / 2 + Math.sin(x * 0.045 + phase) * amp * Math.sin((x / w) * Math.PI);
          if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.stroke();
        phase += active ? 0.16 : 0.04;
      }
      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  }

  // ---------- Overview & Defence Polling ----------
  async function refreshOverview() {
    try {
      const ov = await api("/api/overview");
      state.overview = ov;
      state.authenticated = ov.authenticated;
      state.ownerConfigured = ov.owner.configured;
      if (ov.csrf_token) state.csrf = ov.csrf_token;
      state.languages = ov.languages || [];
      populateLanguageSelects();

      $("brand-meta").textContent = `v${ov.version} · OWNER: ${ov.owner.owner_name} · ${ov.operating_mode.toUpperCase()}`;
      $("sidebar-mode").textContent = ov.operating_mode.toUpperCase();
      $("sidebar-ai").textContent = ov.ai.provider;
      $("sidebar-mp").textContent = ov.master_prompt.integrity_ok ? "VERIFIED" : "ALERT!";
      $("sidebar-mp").style.color = ov.master_prompt.integrity_ok ? "#00ff88" : "#ff5d73";

      const locked = ov.owner.security_locked;
      $("lock-badge").textContent = locked ? "LOCKED" : "UNLOCKED";
      $("lock-badge").classList.toggle("locked", locked);
      $("system-led").classList.toggle("locked", locked);
      $("btn-owner-badge").textContent = ov.authenticated ? "OWNER: ACTIVE" : (ov.owner.configured ? "OWNER LOGIN" : "SETUP OWNER");

      // Badges
      const setBadge = (id, count) => {
        const el = $(id);
        el.hidden = !count;
        el.textContent = count;
      };
      setBadge("nav-draft-badge", ov.pending_drafts);
      setBadge("nav-mem-badge", ov.pending_memories);
      setBadge("nav-err-badge", ov.unresolved_errors);

      // Matrix metrics
      const t = ov.telemetry;
      $("mx-host").textContent = t.hostname;
      $("mx-ram").textContent = t.mem_used_percent != null ? `${t.mem_used_percent}%` : "N/A";
      $("mx-disk").textContent = fmtBytes(t.disk_free_bytes);
      $("mx-load").textContent = t.load_avg ? t.load_avg[0] : "N/A";
      $("mx-bat").textContent = t.battery ? `${t.battery.percent}%` : "N/A";
      $("mx-uptime").textContent = `UP ${t.uptime_seconds}s`;
      $("mx-bind-label").textContent = `${ov.bind_host}:${ov.port}`;

      // Blue HUD panels
      $("hud-status-tag").textContent = locked ? "LOCKED" : "PROTECTED";
      $("hud-core-state").textContent = locked ? "EMERGENCY LOCK" : "CORE ONLINE";
      $("hud-ai-provider").textContent = `${ov.ai.provider} / ${ov.ai.model}`;
      $("hud-cpu").textContent = t.cpu_count;
      $("hud-mem").textContent = t.mem_used_percent != null ? `${t.mem_used_percent}%` : "N/A";
      $("hud-disk").textContent = `${t.disk_used_percent}%`;
      $("hud-bugs").textContent = ov.unresolved_errors;
      $("hud-voice-st").textContent = ov.voice.host_tools?.termux_tts ? "Termux+Web" : "Web Speech";
      $("hud-wa-st").textContent = ov.comms.whatsapp.official_api_configured ? "Cloud API" : "Draft/Handoff";
      $("hud-ig-st").textContent = ov.comms.instagram.official_api_configured ? "Graph API" : "Draft/Handoff";
      $("hud-sms-st").textContent = ov.comms.calls_and_sms.termux_tools?.termux_sms_list ? "Termux API" : "Companion req.";

      $("chat-provider-banner").textContent = `Provider: ${ov.ai.provider} (${ov.ai.model}) · Strict truthfulness: ${ov.ai.truthfulness_strict ? "ON" : "OFF"}`;

      const gates = [
        ["Owner Auth", ov.owner.configured ? "SET" : "SETUP", ov.owner.configured ? "gate-ok" : "gate-warn"],
        ["MASTER_PROMPT", ov.master_prompt.integrity_ok ? "OK" : "TAMPER", ov.master_prompt.integrity_ok ? "gate-ok" : "gate-fail"],
        ["Loopback Bind", ["127.0.0.1", "::1", "localhost"].includes(ov.bind_host) ? "LOCAL" : "EXT", ["127.0.0.1", "::1", "localhost"].includes(ov.bind_host) ? "gate-ok" : "gate-warn"],
        ["Crypto Vault", ov.crypto_backend.startsWith("fernet") ? "FERNET" : "STDLIB", "gate-ok"],
        ["Emergency Lock", locked ? "LOCKED" : "OPEN", locked ? "gate-fail" : "gate-ok"],
        ["Ext AI Perm", ov.ai.external_permission_enabled ? "ON" : "OFF", ov.ai.external_permission_enabled ? "gate-warn" : "gate-ok"],
      ];
      $("hud-gates").innerHTML = gates.map(([k, v, cls]) => `<li><span>${esc(k)}</span><strong class="${cls}">${esc(v)}</strong></li>`).join("");
    } catch (e) {
      $("brand-meta").textContent = `Connection issue: ${e.message}`;
    }
  }

  async function refreshDefence() {
    try {
      const d = await api("/api/defence/status");
      state.defence = d;
      $("mx-reqs").textContent = d.request_count;
      $("hud-errs").textContent = d.error_count;
      state.netHistory.push(d.request_count);
      if (state.netHistory.length > 28) state.netHistory.shift();
      drawNetChart();
      $("hud-audit").innerHTML = (d.audit || []).slice(0, 6)
        .map((a) => `<li><span>${esc(a.event)}</span><small>${esc((a.detail || "").slice(0, 26))}</small></li>`).join("") || "<li>No audit entries.</li>";
      if ($("sec-defence-json")) {
        $("sec-defence-json").textContent = JSON.stringify(d, null, 2);
      }
    } catch { /* silent on transient poll */ }
  }

  function populateLanguageSelects() {
    if (!state.languages.length) return;
    const fill = (el, valKey = "code", selected = "") => {
      if (!el || el.options.length > 2) return;
      const keepFirst = el.id === "draft-lang";
      if (!keepFirst) el.innerHTML = "";
      state.languages.forEach((l) => {
        const opt = document.createElement("option");
        opt.value = l[valKey];
        opt.textContent = `${l.name} (${l[valKey]})`;
        if (selected && opt.value === selected) opt.selected = true;
        el.appendChild(opt);
      });
    };
    fill($("tr-target"), "code", "en");
    fill($("draft-lang"), "code", "");
    fill($("voice-lang"), "speech_locale", "en-IN");
  }

  // ---------- Single Shared Terminal (Commands + Natural AI Chat) ----------
  function _termOutputs() {
    return ["mx-term-out", "hud-term-out", "full-term-out"].map((id) => $(id)).filter(Boolean);
  }

  async function runTermCmd(cmd) {
    const outputs = _termOutputs();
    const trimmed = (cmd || "").trim();
    if (!trimmed) return;
    state.termHistory.unshift(trimmed);
    state.termHistIdx = -1;
    try {
      const res = await api("/api/terminal/exec", "POST", { command: trimmed });
      if (res.action === "clear") {
        outputs.forEach((el) => { el.textContent = ""; });
        return;
      }
      const text = res.ok ? res.output : "ERROR: " + res.error;
      const line = `\n$ ${trimmed}\n${text}\n`;
      outputs.forEach((el) => {
        el.textContent += line;
        el.scrollTop = el.scrollHeight;
      });
    } catch (e) {
      // Seamless standalone Android APK built-in engine fallback
      if (window.ShadowAndroid && typeof window.ShadowAndroid.chatOrCommand === "function") {
        try {
          const raw = window.ShadowAndroid.chatOrCommand(trimmed);
          const parsed = JSON.parse(raw);
          if (parsed.action === "clear") {
            outputs.forEach((el) => { el.textContent = ""; });
            return;
          }
          const line = `\n$ ${trimmed}\n${parsed.output || parsed.error || ""}\n`;
          outputs.forEach((el) => {
            el.textContent += line;
            el.scrollTop = el.scrollHeight;
          });
          return;
        } catch {}
      }
      outputs.forEach((el) => {
        el.textContent += `\n$ ${trimmed}\nERROR: ${e.message}\n`;
        el.scrollTop = el.scrollHeight;
      });
    }
  }

  // ---------- AI Chat ----------
  async function loadConversations() {
    const q = $("chat-search").value.trim();
    const data = await api(`/api/chat/conversations?channel=chat&q=${encodeURIComponent(q)}`);
    const box = $("chat-conv-list");
    if (!data.conversations.length) {
      box.innerHTML = `<div class="muted">No saved chats yet.</div>`;
      return;
    }
    box.innerHTML = data.conversations.map((c) => `
      <div class="conv-item ${c.id === state.activeChatId ? "active" : ""}" data-cid="${c.id}">
        <strong>${esc(c.title)}</strong>
        <small>${esc(c.language)} · ${c.message_count} msgs</small>
      </div>
    `).join("");
    box.querySelectorAll(".conv-item").forEach((el) => {
      el.addEventListener("click", () => selectConversation(Number(el.dataset.cid)));
    });
  }

  async function selectConversation(cid) {
    state.activeChatId = cid;
    const data = await api(`/api/chat/conversations/${cid}/messages`);
    renderChatMessages(data.messages);
    loadConversations();
  }

  function formatSafeMarkdown(raw) {
    let safe = esc(raw);
    safe = safe.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    safe = safe.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
    return safe.replace(/\n/g, "<br>");
  }

  function renderChatMessages(msgs) {
    const box = $("chat-messages");
    if (!msgs.length) {
      box.innerHTML = `<div class="empty-state">Start typing or speaking to SHADOW.</div>`;
      return;
    }
    box.innerHTML = msgs.map((m) => {
      let meta = {};
      try { meta = JSON.parse(m.metadata_json || "{}"); } catch {}
      const provTag = meta.provider ? `<span>${esc(meta.provider)}</span>` : "";
      const confTag = meta.confidence ? `<span>${esc(meta.confidence)}</span>` : "";
      return `
        <div class="msg-bubble ${esc(m.role)}">
          <div>${formatSafeMarkdown(m.content)}</div>
          <div class="msg-meta"><span>${esc(m.role)}</span><span>lang:${esc(m.language)}</span>${provTag}${confTag}</div>
        </div>
      `;
    }).join("");
    box.scrollTop = box.scrollHeight;
  }

  async function sendChat(text, source = "chat") {
    $("chat-typing").hidden = false;
    try {
      const payload = {
        message: text,
        conversation_id: state.activeChatId,
        source,
      };
      if (state.attachment) {
        payload.attachment_name = state.attachment.name;
        payload.attachment_b64 = state.attachment.b64;
      }
      const res = await api("/api/chat/send", "POST", payload);
      state.activeChatId = res.conversation_id;
      state.attachment = null;
      $("chat-file-badge").hidden = true;
      $("chat-file").value = "";
      const msgs = await api(`/api/chat/conversations/${res.conversation_id}/messages`);
      renderChatMessages(msgs.messages);
      loadConversations();
      if ($("chat-auto-speak").checked || (source === "voice" && $("voice-auto-speak").checked)) {
        speakText(res.assistant_message.content, res.detected_language?.speech_locale || $("voice-lang").value);
      }
      return res;
    } finally {
      $("chat-typing").hidden = true;
    }
  }

  // ---------- Voice Assistant (Real Web Speech API + Honest Errors) ----------
  function initBrowserVoices() {
    if (!("speechSynthesis" in window)) return;
    const populate = () => {
      state.voice.voices = window.speechSynthesis.getVoices() || [];
      const sel = $("voice-select");
      if (!sel) return;
      sel.innerHTML = `<option value="">System Default</option>` +
        state.voice.voices.map((v) => `<option value="${esc(v.name)}">${esc(v.name)} (${esc(v.lang)})</option>`).join("");
    };
    populate();
    window.speechSynthesis.onvoiceschanged = populate;
  }

  function speakText(text, lang = "en-IN") {
    if (!("speechSynthesis" in window)) {
      toast("Browser speechSynthesis not available on this device.", "error");
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(String(text || "").slice(0, 1200));
    utter.lang = lang || $("voice-lang").value || "en-IN";
    utter.rate = parseFloat($("voice-rate").value || "1.0");
    const chosenName = $("voice-select").value;
    if (chosenName) {
      const found = state.voice.voices.find((v) => v.name === chosenName);
      if (found) utter.voice = found;
    }
    utter.onstart = () => { state.voice.speaking = true; $("voice-state-pill").textContent = "SPEAKING"; };
    utter.onend = () => { state.voice.speaking = false; $("voice-state-pill").textContent = state.voice.listening ? "LISTENING" : "IDLE"; };
    utter.onerror = (ev) => {
      state.voice.speaking = false;
      $("voice-state-pill").textContent = "IDLE";
      showVoiceError(`Speech output error: ${ev.error || "unknown"}`);
    };
    window.speechSynthesis.speak(utter);
  }

  function showVoiceError(msg) {
    const el = $("voice-error");
    el.hidden = !msg;
    el.textContent = msg;
  }

  function startListening(routeToChat = false) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      showVoiceError("Speech recognition (Web Speech API) is not supported in this browser. Use the text alternative below or Chrome/Edge on Android/Desktop.");
      return;
    }
    showVoiceError("");
    const rec = new SR();
    rec.lang = $("voice-lang").value || "en-IN";
    rec.interimResults = true;
    rec.continuous = false;
    state.voice.recognition = rec;

    rec.onstart = () => {
      state.voice.listening = true;
      $("voice-state-pill").textContent = "LISTENING";
      $("btn-voice-listen").disabled = true;
      $("btn-voice-stop-listen").disabled = false;
    };
    rec.onresult = async (ev) => {
      let interim = "", finalTxt = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const piece = ev.results[i][0].transcript;
        if (ev.results[i].isFinal) finalTxt += piece; else interim += piece;
      }
      if (interim) $("voice-interim").textContent = `Hearing: ${interim}`;
      if (finalTxt.trim()) {
        $("voice-interim").textContent = `Heard: "${finalTxt.trim()}"`;
        if (routeToChat) {
          $("chat-input").value = finalTxt.trim();
          toast("Voice transcript inserted into chat.", "ok");
          return;
        }
        try {
          const res = await sendChat(finalTxt.trim(), "voice");
          const reply = res.assistant_message.content;
          $("voice-last-reply").textContent = reply;
          await api("/api/voice/log", "POST", {
            direction: "conversation", language: rec.lang, transcript: finalTxt.trim(), response: reply, status: "ok",
          });
          if ($("voice-auto-speak").checked) speakText(reply, rec.lang);
          loadVoiceStatus();
        } catch (e) {
          showVoiceError(e.message);
        }
      }
    };
    rec.onerror = async (ev) => {
      const msg = `Microphone/STT error: ${ev.error || "unavailable"}. Use the text alternative below.`;
      showVoiceError(msg);
      await api("/api/voice/log", "POST", {
        direction: "input", language: rec.lang, transcript: "", status: "error", error: ev.error || "stt_error",
      }).catch(() => {});
    };
    rec.onend = () => {
      state.voice.listening = false;
      $("voice-state-pill").textContent = state.voice.speaking ? "SPEAKING" : "IDLE";
      $("btn-voice-listen").disabled = false;
      $("btn-voice-stop-listen").disabled = true;
      if (!routeToChat && $("voice-continuous").checked && !state.voice.speaking) {
        setTimeout(() => { if ($("voice-continuous").checked && state.activeView === "voice") startListening(false); }, 600);
      }
    };
    rec.start();
  }

  async function loadVoiceStatus() {
    const data = await api("/api/voice/status");
    $("voice-tools-status").textContent = JSON.stringify(data.status, null, 2);
    const s = data.status.settings;
    if (s) {
      $("voice-lang").value = s.language || "en-IN";
      $("voice-rate").value = s.rate || 1.0;
      $("voice-rate-val").textContent = s.rate || 1.0;
      $("voice-auto-speak").checked = Boolean(s.auto_speak);
    }
    $("voice-history-body").innerHTML = (data.history || []).map((h) => `
      <tr>
        <td>${esc(h.created_at)}</td><td>${esc(h.direction)}</td><td>${esc(h.language)}</td>
        <td>${esc(h.transcript)}</td><td>${esc((h.response || "").slice(0, 140))}</td>
        <td>${esc(h.error || h.status)}</td>
      </tr>
    `).join("") || `<tr><td colspan="6">No voice entries yet.</td></tr>`;
  }

  // ---------- Communications ----------
  async function loadComms() {
    const ch = $("comms-filter-ch").value;
    const unans = $("comms-unanswered").checked ? "1" : "0";
    const data = await api(`/api/comms/status?channel=${encodeURIComponent(ch)}&unanswered=${unans}`);
    const ig = data.integrations;
    $("comms-status-cards").innerHTML = `
      <div class="card">
        <h3>WhatsApp</h3>
        <div class="mono-tag">${esc(ig.whatsapp.mode)}</div>
        <p class="muted">${esc(ig.whatsapp.note)}</p>
      </div>
      <div class="card">
        <h3>Instagram</h3>
        <div class="mono-tag">${esc(ig.instagram.mode)}</div>
        <p class="muted">${esc(ig.instagram.note)}</p>
      </div>
      <div class="card">
        <h3>Calls &amp; SMS</h3>
        <div class="mono-tag">${esc(ig.calls_and_sms.sms)}</div>
        <p class="muted">${esc(ig.calls_and_sms.note)}</p>
      </div>
    `;
    const inbox = $("comms-inbox-list");
    inbox.innerHTML = (data.inbox || []).map((c) => `
      <div class="conv-item ${c.id === state.activeCommId ? "active" : ""}" data-comm-id="${c.id}">
        <strong>${esc(c.title)} <span class="mono-tag">${esc(c.category)}</span></strong>
        <small>${esc(c.language)} · ${esc((c.last_message || "").slice(0, 60))}</small>
      </div>
    `).join("") || `<div class="muted">No conversations imported yet.</div>`;
    inbox.querySelectorAll(".conv-item").forEach((el) => {
      el.addEventListener("click", () => selectCommThread(Number(el.dataset.commId)));
    });

    $("comms-queue-list").innerHTML = (data.queue || []).map((q) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(q.channel.toUpperCase())} → ${esc(q.recipient)}</strong>
          <span class="mono-tag">${esc(q.status)}</span>
        </div>
        <div>${esc(q.draft_text)}</div>
        ${q.error ? `<small class="gate-warn">${esc(q.error)}</small>` : ""}
        <div class="row">
          ${q.status === "pending_approval" ? `<button class="btn-sm btn-primary" data-q-send="${q.id}">Approve &amp; Send</button><button class="btn-sm btn-danger" data-q-rej="${q.id}">Reject</button>` : ""}
          ${q.handoff_url ? `<a class="btn-chip" href="${esc(q.handoff_url)}" target="_blank" rel="noopener">Open wa.me Handoff ↗</a>` : ""}
        </div>
      </div>
    `).join("") || `<div class="muted">Approval queue is empty.</div>`;

    $("comms-queue-list").querySelectorAll("[data-q-send]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const r = await api("/api/comms/queue/send", "POST", { id: Number(b.dataset.qSend) });
          toast(r.sent ? "Message sent via official API!" : `Manual handoff needed: ${r.error}`, r.sent ? "ok" : "info");
          loadComms(); refreshOverview();
        } catch (e) { toast(e.message, "error"); }
      });
    });
    $("comms-queue-list").querySelectorAll("[data-q-rej]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await api("/api/comms/queue/reject", "POST", { id: Number(b.dataset.qRej) }); loadComms(); } catch (e) { toast(e.message, "error"); }
      });
    });
  }

  async function selectCommThread(cid) {
    state.activeCommId = cid;
    const data = await api(`/api/chat/conversations/${cid}/messages`);
    $("comms-thread-view").innerHTML = data.messages.map((m) =>
      `<div><strong>${esc(m.sender || m.role)} (${esc(m.language)}):</strong> ${esc(m.content)}</div>`
    ).join("<hr>") || "No messages.";
    loadComms();
  }

  // ---------- Devices & Files & Permissions ----------
  async function loadDevices() {
    const data = await api("/api/devices");
    $("dev-local-info").textContent = JSON.stringify(data.local, null, 2);
    $("dev-list").innerHTML = (data.registered || []).map((d) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(d.name)} (${esc(d.platform)})</strong>
          <span class="mono-tag">${esc(d.status)}</span>
        </div>
        <small>${esc(d.device_id)} · last seen: ${esc(d.last_seen || "never")}</small>
        <div class="row">
          <button class="btn-sm" data-dev-approve="${d.id}" data-val="${d.approved ? "0" : "1"}">${d.approved ? "Revoke" : "Approve"}</button>
          <button class="btn-sm btn-danger" data-dev-del="${d.id}">Remove</button>
        </div>
      </div>
    `).join("") || `<div class="muted">No remote devices registered yet.</div>`;

    $("dev-list").querySelectorAll("[data-dev-approve]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await api("/api/devices/approve", "POST", { id: Number(b.dataset.devApprove), approved: b.dataset.val === "1" }); loadDevices(); } catch (e) { toast(e.message, "error"); }
      });
    });
    $("dev-list").querySelectorAll("[data-dev-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await api("/api/devices/delete", "POST", { id: Number(b.dataset.devDel) }); loadDevices(); } catch (e) { toast(e.message, "error"); }
      });
    });
  }

  async function loadFiles(relPath = "") {
    try {
      const q = $("files-search").value.trim();
      const data = await api(`/api/files?path=${encodeURIComponent(relPath)}&q=${encodeURIComponent(q)}`);
      $("files-root-label").textContent = data.root;
      $("files-list").innerHTML = (data.entries || []).map((e) => `
        <div class="list-card">
          <div class="list-card-top">
            <span>${e.is_dir ? "📁" : "📄"} ${esc(e.path)}</span>
            <button class="btn-sm" data-file-open="${esc(e.path)}" data-is-dir="${e.is_dir ? "1" : "0"}">${e.is_dir ? "Open" : "Read"}</button>
          </div>
        </div>
      `).join("") || `<div class="muted">Directory empty.</div>`;
      $("files-list").querySelectorAll("[data-file-open]").forEach((b) => {
        b.addEventListener("click", async () => {
          if (b.dataset.isDir === "1") loadFiles(b.dataset.fileOpen);
          else {
            try {
              const f = await api(`/api/files/read?path=${encodeURIComponent(b.dataset.fileOpen)}`);
              $("file-preview").hidden = false;
              $("file-preview").textContent = f.content;
            } catch (e) { toast(e.message, "error"); }
          }
        });
      });
    } catch (e) {
      $("files-list").innerHTML = `<div class="alert-box warn">${esc(e.message)}</div>`;
    }
  }

  async function loadPermissions() {
    const data = await api("/api/permissions");
    $("permissions-list").innerHTML = (data.permissions || []).map((p) => `
      <div class="list-card">
        <div class="list-card-top">
          <div>
            <strong>${esc(p.label)}</strong> ${p.requires_native ? `<span class="mono-tag">NATIVE/TERMUX</span>` : ""}
            <div class="muted">${esc(p.description)}</div>
          </div>
          <label class="toggle-inline">
            <input type="checkbox" data-perm-key="${esc(p.key)}" ${p.enabled ? "checked" : ""}>
            <span>${p.enabled ? "ON" : "OFF"}</span>
          </label>
        </div>
      </div>
    `).join("");
    $("permissions-list").querySelectorAll("[data-perm-key]").forEach((cb) => {
      cb.addEventListener("change", async () => {
        try {
          await api("/api/permissions", "POST", { key: cb.dataset.permKey, enabled: cb.checked });
          toast(`Permission updated: ${cb.dataset.permKey}`, "ok");
          loadPermissions(); refreshOverview();
        } catch (e) {
          cb.checked = !cb.checked;
          toast(e.message, "error");
        }
      });
    });
  }

  // ---------- Modules ----------
  async function loadModules() {
    const data = await api("/api/modules");
    $("modules-list").innerHTML = (data.modules || []).map((m) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(m.name)} v${esc(m.version)} ${m.builtin ? `<span class="mono-tag">BUILTIN</span>` : ""}</strong>
          <span class="mono-tag">${esc(m.status)}</span>
        </div>
        <div class="muted">${esc(m.description)}</div>
        ${(m.warnings || []).length ? `<div class="alert-box warn">${esc(m.warnings.join(" | "))}</div>` : ""}
        <div class="row">
          ${m.status === "active" ? `<button class="btn-sm btn-primary" data-mod-run="${esc(m.name)}">Run</button>` : ""}
          ${!m.builtin ? `<button class="btn-sm" data-mod-toggle="${esc(m.name)}" data-en="${m.enabled ? "0" : "1"}">${m.enabled ? "Disable" : "Approve & Enable"}</button><button class="btn-sm btn-danger" data-mod-del="${esc(m.name)}">Remove</button>` : ""}
        </div>
      </div>
    `).join("");
    $("modules-list").querySelectorAll("[data-mod-run]").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          const payload = b.dataset.modRun === "unit_calculator" ? { value: 37, conversion: "c_to_f" } : {};
          const r = await api("/api/modules/run", "POST", { name: b.dataset.modRun, payload });
          $("mod-output").hidden = false;
          $("mod-output").textContent = JSON.stringify(r, null, 2);
          toast(`Executed module ${b.dataset.modRun}`, "ok");
        } catch (e) { toast(e.message, "error"); }
      });
    });
    $("modules-list").querySelectorAll("[data-mod-toggle]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await api("/api/modules/toggle", "POST", { name: b.dataset.modToggle, enabled: b.dataset.en === "1" }); loadModules(); } catch (e) { toast(e.message, "error"); }
      });
    });
    $("modules-list").querySelectorAll("[data-mod-del]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await api("/api/modules/remove", "POST", { name: b.dataset.modDel }); loadModules(); } catch (e) { toast(e.message, "error"); }
      });
    });
  }

  // ---------- Memory & Train Mode ----------
  async function loadMemories() {
    const data = await api("/api/memory");
    $("mem-pending-list").innerHTML = (data.pending || []).map((m) => `
      <div class="list-card">
        <div>#${m.id} [${esc(m.category)}] ${esc(m.content)}</div>
        <div class="row">
          <button class="btn-sm btn-primary" data-mem-app="${m.id}">Approve</button>
          <button class="btn-sm btn-danger" data-mem-del="${m.id}">Delete</button>
        </div>
      </div>
    `).join("") || `<div class="muted">No pending memories.</div>`;
    $("mem-approved-list").innerHTML = (data.approved || []).map((m) => `
      <div class="list-card">
        <div class="list-card-top">
          <span>#${m.id} [${esc(m.category)}] ${esc(m.content)}</span>
          <button class="btn-sm btn-danger" data-mem-del="${m.id}">Delete</button>
        </div>
      </div>
    `).join("") || `<div class="muted">No approved memories yet.</div>`;

    document.querySelectorAll("[data-mem-app]").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/memory/approve", "POST", { id: Number(b.dataset.memApp) }); loadMemories(); refreshOverview(); } catch (e) { toast(e.message, "error"); }
    }));
    document.querySelectorAll("[data-mem-del]").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/memory/delete", "POST", { id: Number(b.dataset.memDel) }); loadMemories(); refreshOverview(); } catch (e) { toast(e.message, "error"); }
    }));
  }

  async function loadTrain() {
    const data = await api("/api/train");
    $("train-records-list").innerHTML = (data.records || []).map((r) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>[${esc(r.kind)}] ${esc(r.title)}</strong>
          <span class="mono-tag">${esc(r.language)}</span>
        </div>
        <div class="muted">${esc(r.content.slice(0, 180))}</div>
        <button class="btn-sm btn-danger" data-tr-del="${r.id}">Delete</button>
      </div>
    `).join("") || `<div class="muted">No training records yet.</div>`;
    $("train-records-list").querySelectorAll("[data-tr-del]").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/train/delete", "POST", { id: Number(b.dataset.trDel) }); loadTrain(); } catch (e) { toast(e.message, "error"); }
    }));
  }

  async function loadMasterPrompt() {
    const mp = await api("/api/master-prompt");
    $("mp-integrity-badge").textContent = mp.integrity_ok ? `VERIFIED (${mp.sha256.slice(0, 12)})` : "INTEGRITY ALERT";
    $("master-prompt-view").textContent = mp.content || "Missing MASTER_PROMPT.md";
  }

  // ---------- Security & Errors ----------
  async function loadAuditConfig() {
    const data = await api("/api/security/audit");
    $("sec-audit-checks").innerHTML = (data.checks || []).map((c) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(c.title)}</strong>
          <span class="mono-tag ${c.status === "pass" ? "gate-ok" : (c.status === "warn" ? "gate-warn" : "gate-fail")}">${esc(c.status.toUpperCase())}</span>
        </div>
        <div class="muted">${esc(c.detail)}</div>
      </div>
    `).join("");
  }

  async function loadErrors() {
    const data = await api("/api/errors");
    $("errors-list").innerHTML = (data.errors || []).map((e) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(e.module)} · ${esc(e.error_type)}</strong>
          <span class="mono-tag">${e.resolved ? "RESOLVED" : "OPEN"}</span>
        </div>
        <div>${esc(e.message)}</div>
        <div class="helper-box">Suggested fix: ${esc(e.suggested_fix)}</div>
        ${!e.resolved ? `<button class="btn-sm" data-err-res="${e.id}">Mark Resolved</button>` : ""}
      </div>
    `).join("") || `<div class="alert-box success">No application errors logged.</div>`;
    $("errors-list").querySelectorAll("[data-err-res]").forEach((b) => b.addEventListener("click", async () => {
      try { await api("/api/errors/resolve", "POST", { id: Number(b.dataset.errRes) }); loadErrors(); refreshOverview(); } catch (e) { toast(e.message, "error"); }
    }));
  }

  // ---------- Owner Control Panel ----------
  async function loadOwnerPanel() {
    const data = await api("/api/owner/profile");
    state.authenticated = data.authenticated;
    state.ownerConfigured = data.profile.configured;
    if (data.csrf_token) state.csrf = data.csrf_token;

    $("owner-setup-box").hidden = data.profile.configured;
    $("owner-login-box").hidden = !data.profile.configured || data.authenticated;
    $("owner-signed-box").hidden = !data.authenticated;
    $("owner-signed-name").textContent = data.profile.owner_name;
    $("crypto-backend-label").textContent = `Active secret encryption backend: ${data.crypto_backend}`;

    const aiCfg = await api("/api/ai/config");
    $("ai-provider").value = aiCfg.provider;
    $("ai-model").value = aiCfg.model;
    $("ai-base-url").value = aiCfg.base_url;
    $("ai-temp").value = aiCfg.temperature;
    $("ai-strict").checked = aiCfg.truthfulness_strict;

    $("secrets-list").innerHTML = (data.secrets || []).map((s) => `
      <div class="list-card">
        <div class="list-card-top">
          <strong>${esc(s.key)}</strong>
          <span class="mono-tag">${esc(s.masked_value)}</span>
        </div>
        <small>${esc(s.backend)} · healthy: ${s.healthy}</small>
      </div>
    `).join("") || `<div class="muted">${data.authenticated ? "No secrets stored yet." : "Sign in as owner to manage encrypted secrets."}</div>`;

    const db = await api("/api/db/stats");
    $("db-stats-box").textContent = JSON.stringify(db.stats, null, 2);
    if ($("owner-op-mode") && data.settings?.operating_mode) {
      $("owner-op-mode").value = data.settings.operating_mode;
    }
    const ver = await api("/api/version");
    if ($("version-status-box")) {
      $("version-status-box").textContent = JSON.stringify({
        version: ver.version,
        commit: ver.commit,
        branch: ver.branch,
        compatibility: ver.compatibility,
        last_update_check: ver.last_update_check,
        backups_count: ver.backups_count,
      }, null, 2);
    }
    $("backups-list").innerHTML = (db.backups || []).map((b) => `
      <div class="list-card">
        <div class="list-card-top">
          <span>${esc(b.filename)} (${fmtBytes(b.size_bytes)})</span>
          <button class="btn-sm" data-restore="${esc(b.filename)}">Restore</button>
        </div>
      </div>
    `).join("") || `<div class="muted">No backups yet.</div>`;
    $("backups-list").querySelectorAll("[data-restore]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm(`Restore backup ${b.dataset.restore}? A pre-restore safety backup will be created first.`)) return;
      try { await api("/api/db/restore", "POST", { filename: b.dataset.restore }); toast("Backup restored.", "ok"); loadOwnerPanel(); } catch (e) { toast(e.message, "error"); }
    }));
  }

  // ---------- Event Bindings ----------
  function bindEvents() {
    document.querySelectorAll(".mode-btn").forEach((b) => b.addEventListener("click", () => setUiMode(b.dataset.uiMode, true)));
    document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
    document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.goto)));
    $("btn-nav-toggle").addEventListener("click", () => $("sidebar").classList.toggle("open"));
    $("btn-owner-badge").addEventListener("click", () => switchView("owner"));

    // Single shared terminal bound in both Matrix and Blue HUD modes
    [["mx-term-form", "mx-term-input"], ["hud-term-form", "hud-term-input"], ["full-term-form", "full-term-input"]].forEach(([fId, iId]) => {
      const formEl = $(fId);
      const inputEl = $(iId);
      if (!formEl || !inputEl) return;
      formEl.addEventListener("submit", (e) => {
        e.preventDefault();
        const val = inputEl.value;
        inputEl.value = "";
        runTermCmd(val);
      });
      inputEl.addEventListener("keydown", (e) => {
        if (e.key === "ArrowUp" && state.termHistory.length) {
          e.preventDefault();
          state.termHistIdx = Math.min(state.termHistIdx + 1, state.termHistory.length - 1);
          inputEl.value = state.termHistory[state.termHistIdx];
        } else if (e.key === "ArrowDown") {
          e.preventDefault();
          state.termHistIdx = Math.max(state.termHistIdx - 1, -1);
          inputEl.value = state.termHistIdx >= 0 ? state.termHistory[state.termHistIdx] : "";
        }
      });
    });
    document.querySelectorAll("[data-term-cmd]").forEach((c) => c.addEventListener("click", () => runTermCmd(c.dataset.termCmd)));
    [["btn-mx-mic", "mx-term-input"], ["btn-hud-mic", "hud-term-input"]].forEach(([btnId, inpId]) => {
      $(btnId)?.addEventListener("click", () => {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) { toast("Voice STT unavailable in this browser. Type directly in the terminal.", "info"); return; }
        const rec = new SR();
        rec.lang = $("voice-lang")?.value || "hi-IN";
        rec.onresult = (ev) => {
          const spoken = ev.results?.[0]?.[0]?.transcript || "";
          if (spoken) {
            $(inpId).value = spoken;
            runTermCmd(spoken);
          }
        };
        rec.onerror = (ev) => toast(`Mic error: ${ev.error}`, "error");
        rec.start();
        toast("Listening... speak now", "info");
      });
    });

    // Chat
    $("btn-new-chat").addEventListener("click", () => { state.activeChatId = null; renderChatMessages([]); });
    $("chat-search").addEventListener("input", () => loadConversations());
    $("chat-file").addEventListener("change", async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => {
        const b64 = String(reader.result || "").split(",")[1] || "";
        state.attachment = { name: f.name, b64 };
        $("chat-file-badge").hidden = false;
        $("chat-file-badge").textContent = `${f.name} (${fmtBytes(f.size)})`;
      };
      reader.readAsDataURL(f);
    });
    $("btn-chat-mic").addEventListener("click", () => startListening(true));
    $("chat-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const txt = $("chat-input").value.trim();
      if (!txt && !state.attachment) return;
      $("chat-input").value = "";
      try { await sendChat(txt, "chat"); } catch (err) { toast(err.message, "error"); }
    });
    $("btn-translate").addEventListener("click", async () => {
      const txt = $("tr-input").value.trim();
      if (!txt) return;
      try {
        const r = await api("/api/chat/translate", "POST", { text: txt, target_language: $("tr-target").value });
        $("tr-output").textContent = r.translated ? r.result : `Note: ${r.error}`;
      } catch (e) { toast(e.message, "error"); }
    });

    // Voice
    $("voice-rate").addEventListener("input", () => { $("voice-rate-val").textContent = $("voice-rate").value; });
    $("btn-voice-listen").addEventListener("click", () => startListening(false));
    $("btn-voice-stop-listen").addEventListener("click", () => {
      $("voice-continuous").checked = false;
      if (state.voice.recognition) state.voice.recognition.stop();
    });
    $("btn-voice-stop-speak").addEventListener("click", () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      state.voice.speaking = false;
      $("voice-state-pill").textContent = "IDLE";
    });
    $("btn-test-voice").addEventListener("click", () => speakText("SHADOW voice engine is ready.", $("voice-lang").value));
    $("voice-text-fallback").addEventListener("submit", async (e) => {
      e.preventDefault();
      const txt = $("voice-fallback-input").value.trim();
      if (!txt) return;
      $("voice-fallback-input").value = "";
      try {
        const res = await sendChat(txt, "voice");
        $("voice-last-reply").textContent = res.assistant_message.content;
        speakText(res.assistant_message.content, $("voice-lang").value);
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-save-voice-settings").addEventListener("click", async () => {
      try {
        await api("/api/voice/settings", "POST", {
          language: $("voice-lang").value, rate: parseFloat($("voice-rate").value),
          voice_name: $("voice-select").value, auto_speak: $("voice-auto-speak").checked,
        });
        toast("Voice settings saved.", "ok");
      } catch (e) { toast(e.message, "error"); }
    });

    // Comms
    $("comms-filter-ch").addEventListener("change", loadComms);
    $("comms-unanswered").addEventListener("change", loadComms);
    $("comms-ingest-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/comms/ingest", "POST", {
          channel: $("ingest-channel").value, contact_name: $("ingest-name").value,
          contact_handle: $("ingest-handle").value, content: $("ingest-content").value,
        });
        $("ingest-content").value = "";
        state.activeCommId = r.conversation_id;
        toast("Incoming message imported to inbox.", "ok");
        selectCommThread(r.conversation_id);
      } catch (err) { toast(err.message, "error"); }
    });
    $("comms-draft-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.activeCommId) { toast("Select a conversation first.", "error"); return; }
      try {
        await api("/api/comms/draft", "POST", {
          conversation_id: state.activeCommId,
          instruction: $("draft-instruction").value,
          target_language: $("draft-lang").value,
        });
        $("draft-instruction").value = "";
        toast("Reply draft queued for owner approval.", "ok");
        loadComms(); refreshOverview();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-comms-summarize").addEventListener("click", async () => {
      if (!state.activeCommId) return;
      const r = await api(`/api/comms/conversations/${state.activeCommId}/summarize`, "POST", {});
      toast(`Summary (${r.method}): ${r.summary}`, "info");
    });
    $("comms-config-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/comms/config", "POST", {
          whatsapp_phone_number_id: $("wa-phone-id").value,
          whatsapp_access_token: $("wa-token").value,
          instagram_user_id: $("ig-user-id").value,
          instagram_access_token: $("ig-token").value,
        });
        $("wa-token").value = ""; $("ig-token").value = "";
        toast("Integration configuration saved securely.", "ok");
        loadComms();
      } catch (err) { toast(err.message, "error"); }
    });

    // Devices & Files
    $("dev-launch-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/devices/launch", "POST", { target: $("dev-launch-url").value });
        toast(r.launched ? `Launched via ${r.tool}` : r.error, r.launched ? "ok" : "info");
      } catch (err) { toast(err.message, "error"); }
    });
    $("dev-register-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/devices/register", "POST", { name: $("dev-reg-name").value, platform: $("dev-reg-platform").value });
        $("dev-reg-name").value = "";
        $("dev-token-alert").hidden = false;
        $("dev-token-alert").textContent = `Device ${r.device_id} registered! Save pairing token now (shown once): ${r.pairing_token}`;
        loadDevices();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-files-refresh").addEventListener("click", () => loadFiles(""));
    $("files-search").addEventListener("keydown", (e) => { if (e.key === "Enter") loadFiles(""); });

    // Modules
    $("module-stage-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/modules/stage", "POST", { filename: $("mod-filename").value, source: $("mod-source").value });
        $("mod-output").hidden = false;
        $("mod-output").textContent = JSON.stringify(r, null, 2);
        toast("Module staged in quarantine. Review before enabling.", "ok");
        loadModules();
      } catch (err) { toast(err.message, "error"); }
    });

    // Memory & Train
    $("mem-propose-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/memory/propose", "POST", { category: $("mem-cat").value, content: $("mem-content").value });
        $("mem-content").value = "";
        toast("Memory proposal saved for owner approval.", "ok");
        loadMemories(); refreshOverview();
      } catch (err) { toast(err.message, "error"); }
    });
    $("train-add-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/train/add", "POST", {
          kind: $("train-kind").value, title: $("train-title").value,
          tags: $("train-tags").value, content: $("train-content").value,
        });
        $("train-title").value = ""; $("train-content").value = "";
        toast("Training record stored for retrieval & data.jsonl.", "ok");
        loadTrain();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-export-jsonl").addEventListener("click", async () => {
      try {
        const r = await api("/api/train/export", "POST", {});
        toast(`Exported ${r.count} records to ${r.path}`, "ok");
      } catch (err) { toast(err.message, "error"); }
    });

    // Security & Errors
    $("btn-run-audit").addEventListener("click", loadAuditConfig);
    $("btn-ack-alerts").addEventListener("click", async () => {
      try { await api("/api/defence/ack", "POST", {}); toast("Auth alerts acknowledged.", "ok"); refreshDefence(); } catch (e) { toast(e.message, "error"); }
    });
    $("sec-validate-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/security/validate", "POST", { target: $("sec-target-ip").value });
        $("sec-validate-out").hidden = false;
        $("sec-validate-out").textContent = JSON.stringify(r, null, 2);
      } catch (err) { toast(err.message, "error"); }
    });
    $("sec-port-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const ports = $("sec-port-list").value.split(",").map((s) => parseInt(s.trim(), 10)).filter(Boolean);
        const r = await api("/api/security/port-check", "POST", {
          target: $("sec-port-ip").value, ports, authorized: $("sec-port-auth").checked,
        });
        $("sec-port-out").hidden = false;
        $("sec-port-out").textContent = JSON.stringify(r, null, 2);
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-lock-on").addEventListener("click", async () => {
      try { await api("/api/owner/lock", "POST", { locked: true }); toast("Emergency lock activated.", "ok"); refreshOverview(); } catch (e) { toast(e.message, "error"); }
    });
    $("btn-lock-off").addEventListener("click", async () => {
      try { await api("/api/owner/lock", "POST", { locked: false }); toast("System unlocked.", "ok"); refreshOverview(); } catch (e) { toast(e.message, "error"); }
    });
    $("btn-syntax-check").addEventListener("click", async () => {
      try {
        const r = await api("/api/errors/syntax-check", "POST", {});
        $("repair-test-output").hidden = false;
        $("repair-test-output").textContent = JSON.stringify(r, null, 2);
      } catch (e) { toast(e.message, "error"); }
    });
    $("btn-self-test").addEventListener("click", async () => {
      try {
        const r = await api("/api/errors/self-test", "POST", {});
        $("repair-test-output").hidden = false;
        $("repair-test-output").textContent = r.output || JSON.stringify(r, null, 2);
        toast(r.ok ? "All self-tests passed." : "Self-tests reported failures.", r.ok ? "ok" : "error");
      } catch (e) { toast(e.message, "error"); }
    });

    // Owner Control
    $("owner-setup-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/owner/setup", "POST", {
          owner_name: $("setup-name").value, owner_id: $("setup-id").value, pin: $("setup-pin").value,
        });
        state.csrf = r.csrf_token;
        $("setup-pin").value = "";
        toast("Owner setup complete! Signed in.", "ok");
        await refreshOverview(); loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
    $("owner-login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/owner/login", "POST", { pin: $("login-pin").value });
        state.csrf = r.csrf_token;
        $("login-pin").value = "";
        toast("Owner signed in.", "ok");
        await refreshOverview(); loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-owner-logout").addEventListener("click", async () => {
      await api("/api/owner/logout", "POST", {});
      state.csrf = "";
      toast("Signed out.", "info");
      await refreshOverview(); loadOwnerPanel();
    });
    $("btn-revoke-sessions").addEventListener("click", async () => {
      try { await api("/api/owner/sessions/revoke-all", "POST", {}); state.csrf = ""; toast("All sessions revoked.", "ok"); await refreshOverview(); loadOwnerPanel(); } catch (e) { toast(e.message, "error"); }
    });
    $("owner-profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await api("/api/owner/profile", "POST", { owner_name: $("owner-new-name").value }); toast("Owner name updated.", "ok"); refreshOverview(); loadOwnerPanel(); } catch (err) { toast(err.message, "error"); }
    });
    $("owner-pin-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/owner/pin", "POST", { current_pin: $("pin-current").value, new_pin: $("pin-new").value });
        $("pin-current").value = ""; $("pin-new").value = ""; state.csrf = "";
        toast("PIN rotated. Please sign in again.", "ok");
        await refreshOverview(); loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
    $("ai-config-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/ai/config", "POST", {
          provider: $("ai-provider").value, model: $("ai-model").value,
          base_url: $("ai-base-url").value, temperature: parseFloat($("ai-temp").value),
          truthfulness_strict: $("ai-strict").checked,
        });
        if ($("owner-op-mode")) {
          await api("/api/settings", "POST", { operating_mode: $("owner-op-mode").value });
        }
        toast("AI configuration & mode updated.", "ok");
        refreshOverview();
      } catch (err) { toast(err.message, "error"); }
    });
    $("secret-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/secrets", "POST", { key: $("secret-key").value, value: $("secret-value").value });
        $("secret-value").value = "";
        toast("Secret encrypted and stored.", "ok");
        loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-create-backup").addEventListener("click", async () => {
      try { const r = await api("/api/db/backup", "POST", { label: "owner" }); toast(`Backup created: ${r.filename}`, "ok"); loadOwnerPanel(); } catch (err) { toast(err.message, "error"); }
    });
    $("btn-check-updates")?.addEventListener("click", async () => {
      try {
        const r = await api("/api/updates/check", "POST", {});
        $("update-check-result").hidden = false;
        $("update-check-result").textContent = `${r.reason} (local: ${r.local_version} / ${r.local_commit}, remote: ${r.remote_version || "n/a"} / ${r.remote_commit || "n/a"})`;
        loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
    $("btn-update-backup")?.addEventListener("click", async () => {
      try {
        const r = await api("/api/updates/backup", "POST", {});
        toast(`Pre-update backup saved: ${r.backup.filename} (rollback commit ${r.rollback_commit.slice(0, 7)})`, "ok");
        loadOwnerPanel();
      } catch (err) { toast(err.message, "error"); }
    });
  }

  // ---------- Boot ----------
  document.addEventListener("DOMContentLoaded", () => {
    setUiMode(state.uiMode);
    bindEvents();
    initBrowserVoices();
    startMatrixRain();
    startDigitalGlobe();
    startBlueHudCanvas();
    startVoiceWave();
    refreshOverview();
    refreshDefence();
    setInterval(refreshDefence, 3500);
    setInterval(refreshOverview, 12000);
  });
})();
