document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const btnModelDropdown = document.getElementById("btn-model-dropdown");
    const selectedModelText = document.getElementById("selected-model-text");
    const panelModelDropdown = document.getElementById("panel-model-dropdown");
    
    const btnOpenDocModal = document.getElementById("btn-open-doc-modal");
    const btnCloseDocModal = document.getElementById("btn-close-doc-modal");
    const modalDocSearch = document.getElementById("modal-doc-search");
    const inputSearchDoc = document.getElementById("input-search-doc");
    const docModalList = document.getElementById("doc-modal-list");
    const selectedDocText = document.getElementById("selected-doc-text");
    const activeDocName = document.getElementById("active-doc-name");

    const sessionList = document.getElementById("session-list");
    const chatMessages = document.getElementById("chat-messages");
    const welcomeScreen = document.getElementById("welcome-screen");
    const userInput = document.getElementById("user-input");
    const btnSend = document.getElementById("btn-send");
    const btnNewChat = document.getElementById("btn-new-chat");
    const btnWebToggle = document.getElementById("btn-web-toggle");
    const btnUpload = document.getElementById("btn-upload");
    const inputUpload = document.getElementById("input-upload");
    const uploadStatus = document.getElementById("upload-status");
    const statusDot = document.getElementById("status-dot");
    const statusText = document.getElementById("status-text");
    const offlineBanner = document.getElementById("offline-banner");

    // Also the name stored in the database for chats without a document.
    const GENERAL_MODE_NAME = "Genel AI & Web Araması";
    const fallbackBadge = () => `<div class="fallback-badge"><i class="fa-solid fa-triangle-exclamation"></i> <span>${t("general_badge")}</span></div>`;

    // State Variables
    let currentSessionId = null;
    const MODEL_STORAGE_KEY = "rag_selected_model";
    let selectedModelId = null;
    let defaultModelId = null;
    let modelListError = null;
    let selectedDocPath = null;
    let isWebSearchActive = false;
    let isBusy = false;
    let wasOffline = false;
    let documents = [];
    let models = [];

    // Initialize App
    init();

    async function init() {
        applyTranslations();
        setupEventListeners();
        await Promise.all([loadModels(), loadDocuments(), loadSessions()]);
        await checkHealth();
        setInterval(checkHealth, 5000);
    }

    function setupEventListeners() {
        btnNewChat.addEventListener("click", handleNewChat);
        btnSend.addEventListener("click", handleSendMessage);
        document.getElementById("btn-language").addEventListener("click", switchLanguage);
        btnUpload.addEventListener("click", () => inputUpload.click());
        inputUpload.addEventListener("change", handleUpload);
        document.getElementById("toggle-sidebar").addEventListener("click", () => {
            document.querySelector(".sidebar").classList.toggle("collapsed");
        });
        
        userInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSendMessage();
            }
        });

        btnWebToggle.addEventListener("click", () => {
            isWebSearchActive = !isWebSearchActive;
            btnWebToggle.classList.toggle("active", isWebSearchActive);
        });

        // Model Dropdown Toggle
        btnModelDropdown.addEventListener("click", (e) => {
            e.stopPropagation();
            panelModelDropdown.classList.toggle("hidden");
            btnModelDropdown.parentElement.classList.toggle("open", !panelModelDropdown.classList.contains("hidden"));
        });

        // Close Dropdown when clicking outside
        document.addEventListener("click", () => {
            panelModelDropdown.classList.add("hidden");
            btnModelDropdown.parentElement.classList.remove("open");
        });

        // Document Search Modal Controls
        btnOpenDocModal.addEventListener("click", () => {
            modalDocSearch.classList.remove("hidden");
            inputSearchDoc.value = "";
            filterAndRenderDocModal("");
            setTimeout(() => inputSearchDoc.focus(), 100);
        });

        btnCloseDocModal.addEventListener("click", () => {
            modalDocSearch.classList.add("hidden");
        });

        modalDocSearch.addEventListener("click", (e) => {
            if (e.target === modalDocSearch) {
                modalDocSearch.classList.add("hidden");
            }
        });

        inputSearchDoc.addEventListener("input", (e) => {
            filterAndRenderDocModal(e.target.value.trim());
        });

        // Auto-expand textarea
        userInput.addEventListener("input", function() {
            this.style.height = "auto";
            this.style.height = (this.scrollHeight) + "px";
        });
    }

    // fetch() that tells the server which language to use for its messages.
    function api(url, options = {}) {
        return fetch(url, { ...options, headers: { ...options.headers, "X-UI-Language": uiLanguage } });
    }

    async function switchLanguage() {
        if (isBusy) return;
        uiLanguage = uiLanguage === "tr" ? "en" : "tr";
        localStorage.setItem(LANGUAGE_STORAGE_KEY, uiLanguage);
        applyTranslations();
        await Promise.all([loadModels(), loadSessions(), checkHealth()]);
        if (currentSessionId) await openSession(currentSessionId);
        else updateDocumentButton();
    }

    async function loadModels(refresh = false) {
        try {
            const res = await api(`/api/models${refresh ? "?refresh=true" : ""}`);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            models = data.models || [];
            defaultModelId = data.active_model;
            modelListError = data.error;
            selectModel(selectedModelId || localStorage.getItem(MODEL_STORAGE_KEY));
        } catch (e) {
            console.error("Loading models failed:", e);
            modelListError = t("models_failed");
            renderModelDropdown();
        }
    }

    // Groq retires models regularly: fall back to the default if the id is no longer live.
    function selectModel(modelId) {
        selectedModelId = models.some(m => m.id === modelId) ? modelId : defaultModelId;
        renderModelDropdown();
    }

    function renderModelDropdown() {
        panelModelDropdown.innerHTML = "";

        const header = document.createElement("div");
        header.className = "model-panel-header";
        header.innerHTML = `
            <span>${t("models_title", { n: models.length })}</span>
            <button type="button" class="btn-refresh-models" title="${t("models_refresh_title")}">
                <i class="fa-solid fa-rotate"></i> ${t("models_refresh")}
            </button>
        `;
        header.addEventListener("click", (e) => e.stopPropagation());
        header.querySelector("button").addEventListener("click", async (e) => {
            e.currentTarget.disabled = true;
            await loadModels(true);
        });
        panelModelDropdown.appendChild(header);

        if (modelListError) {
            const error = document.createElement("div");
            error.className = "model-panel-error";
            error.textContent = modelListError;
            panelModelDropdown.appendChild(error);
        }

        models.forEach(m => {
            const card = document.createElement("div");
            card.className = `model-option-card ${m.id === selectedModelId ? 'selected' : ''}`;
            card.innerHTML = `
                <div class="model-card-header">
                    <span class="model-card-title">${escapeHtml(m.name)}</span>
                    <span class="model-badge">${escapeHtml(m.badge)}</span>
                </div>
                <div class="model-card-desc">${escapeHtml(m.desc)}</div>
            `;

            card.addEventListener("click", () => {
                localStorage.setItem(MODEL_STORAGE_KEY, m.id);
                panelModelDropdown.classList.add("hidden");
                btnModelDropdown.parentElement.classList.remove("open");
                selectModel(m.id);
            });

            panelModelDropdown.appendChild(card);
        });

        const currentM = models.find(m => m.id === selectedModelId);
        selectedModelText.textContent = currentM ? currentM.name : t("select_model");
    }

    async function loadDocuments() {
        try {
            const res = await api("/api/documents");
            const data = await res.json();
            documents = data.documents || [];

            if (!currentSessionId) updateDocumentButton();
        } catch (e) {
            console.error("Loading documents failed:", e);
        }
    }

    function filterAndRenderDocModal(query) {
        docModalList.innerHTML = "";

        // Chatting without a document is always the first option
        const genelItem = document.createElement("div");
        genelItem.className = "doc-card-item";
        genelItem.style.border = "1px solid var(--accent-primary)";
        genelItem.style.backgroundColor = "rgba(139, 92, 246, 0.1)";
        genelItem.innerHTML = `
            <div class="doc-card-left">
                <div class="doc-type-icon" style="background:linear-gradient(135deg, #8b5cf6, #6366f1); color:white;">
                    <i class="fa-solid fa-globe"></i>
                </div>
                <div class="doc-info">
                    <span class="doc-name" style="color:var(--accent-primary); font-weight:700;">🌐 ${t("general_mode")}</span>
                    <span class="doc-folder">${t("general_mode_text")}</span>
                </div>
            </div>
            <i class="fa-solid fa-chevron-right" style="color:var(--accent-primary); font-size:12px;"></i>
        `;

        genelItem.addEventListener("click", () => {
            selectedDocPath = "__GENEL_AI__";
            modalDocSearch.classList.add("hidden");
            createNewSession(GENERAL_MODE_NAME, "__GENEL_AI__").catch(e => alert(errorMessage(e)));
        });

        docModalList.appendChild(genelItem);

        const queryLower = query.toLowerCase();
        const filtered = documents.filter(d => 
            d.name.toLowerCase().includes(queryLower) || 
            d.folder.toLowerCase().includes(queryLower)
        );

        if (filtered.length === 0) {
            const empty = document.createElement("div");
            empty.className = "doc-empty";
            empty.textContent = query ? t("no_match") : t("no_documents");
            docModalList.appendChild(empty);
        }

        filtered.forEach(d => {
            const ext = d.name.split('.').pop().toLowerCase();
            let iconClass = "fa-file-pdf";
            let typeClass = "pdf";

            if (ext === "docx" || ext === "doc") {
                iconClass = "fa-file-word";
                typeClass = "docx";
            } else if (ext === "pptx" || ext === "ppt") {
                iconClass = "fa-file-powerpoint";
                typeClass = "pptx";
            }

            const item = document.createElement("div");
            item.className = "doc-card-item";
            item.innerHTML = `
                <div class="doc-card-left">
                    <div class="doc-type-icon ${typeClass}">
                        <i class="fa-solid ${iconClass}"></i>
                    </div>
                    <div class="doc-info">
                        <span class="doc-name" title="${escapeHtml(d.name)}">${escapeHtml(d.name)}</span>
                        <span class="doc-folder"><i class="fa-regular fa-folder"></i> ${escapeHtml(d.folder)}</span>
                    </div>
                </div>
                <i class="fa-solid fa-chevron-right" style="color:var(--text-muted); font-size:12px;"></i>
            `;

            item.addEventListener("click", () => {
                selectedDocPath = d.path;
                selectedDocText.textContent = d.name;
                activeDocName.textContent = d.name;
                modalDocSearch.classList.add("hidden");
                createNewSession(d.name, d.path).catch(e => alert(errorMessage(e)));
            });

            docModalList.appendChild(item);
        });
    }

    async function loadSessions() {
        try {
            const res = await api("/api/sessions");
            const data = await res.json();
            const sessions = data.sessions || [];

            sessionList.innerHTML = "";
            if (sessions.length === 0) {
                sessionList.innerHTML = `<div style="font-size:12px; color:var(--text-muted); padding:8px;">${t("no_chats")}</div>`;
                return;
            }

            sessions.forEach(s => {
                const item = document.createElement("div");
                item.className = `session-item ${s.id === currentSessionId ? 'active' : ''}`;
                item.innerHTML = `
                    <span class="session-title-text" title="${escapeHtml(s.title)}">${escapeHtml(s.title === GENERAL_MODE_NAME ? t("general_mode") : s.title)}</span>
                    <button class="btn-delete-session" data-id="${s.id}" title="${t("delete_chat")}">
                        <i class="fa-solid fa-trash-can"></i>
                    </button>
                `;

                item.addEventListener("click", (e) => {
                    if (!e.target.closest(".btn-delete-session")) {
                        openSession(s.id);
                    }
                });

                const btnDel = item.querySelector(".btn-delete-session");
                btnDel.addEventListener("click", async (e) => {
                    e.stopPropagation();
                    if (confirm(t("confirm_delete"))) {
                        await deleteSession(s.id);
                    }
                });

                sessionList.appendChild(item);
            });
        } catch (e) {
            console.error("Loading chats failed:", e);
        }
    }

    // Throws on failure; callers show the error.
    async function createNewSession(docName, docPath) {
        const res = await api("/api/sessions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ doc_path: docPath, model_name: selectedModelId, title: docName })
        });
        await ensureOk(res);
        await openSession((await res.json()).id);
    }

    async function openSession(sessionId) {
        currentSessionId = sessionId;
        await loadSessions();
        
        try {
            const res = await api(`/api/sessions/${sessionId}`);
            const data = await res.json();
            const session = data.session;
            const messages = data.messages || [];

            const docLabel = session.doc_name === GENERAL_MODE_NAME ? `🌐 ${t("general_mode")}` : session.doc_name;
            activeDocName.textContent = docLabel;
            selectedDocText.textContent = docLabel;
            selectModel(session.model_name || selectedModelId);

            selectedDocPath = session.doc_path;
            chatMessages.innerHTML = "";

            messages.forEach(msg => {
                renderMessageBubble(msg.role, msg.content, msg.context, msg.is_fallback);
            });

            scrollToBottom();
        } catch (e) {
            console.error("Loading the chat failed:", e);
        }
    }

    async function deleteSession(sessionId) {
        try {
            await api(`/api/sessions/${sessionId}`, { method: "DELETE" });
            if (currentSessionId === sessionId) {
                showWelcome();
            }
            await loadSessions();
        } catch (e) {
            console.error("Deleting the chat failed:", e);
        }
    }

    function handleNewChat() {
        if (selectedDocPath) {
            const docObj = documents.find(d => d.path === selectedDocPath);
            if (docObj) {
                createNewSession(docObj.name, docObj.path).catch(e => alert(errorMessage(e)));
                return;
            }
        }
        showWelcome();
        loadSessions();
    }

    async function handleSendMessage() {
        const text = userInput.value.trim();
        if (!text || isBusy) return;
        setBusy(true);

        welcomeScreen.remove();
        let contentDiv = null;
        try {
            if (!currentSessionId) {
                const doc = documents.find(d => d.path === selectedDocPath);
                await createNewSession(doc ? doc.name : GENERAL_MODE_NAME, doc ? doc.path : "__GENEL_AI__");
            }
            renderMessageBubble("user", text);
            userInput.value = "";
            userInput.style.height = "auto";
            contentDiv = createAssistantShell().querySelector(".message-content");
            scrollToBottom();
            await streamAnswer(text, contentDiv);
        } catch (e) {
            if (!contentDiv) contentDiv = createAssistantShell().querySelector(".message-content");
            contentDiv.innerHTML = `<span class="error-text">❌ ${escapeHtml(errorMessage(e))}</span>`;
            scrollToBottom();
        } finally {
            setBusy(false);
            loadSessions();
        }
    }

    async function streamAnswer(question, contentDiv) {
        const response = await api("/api/chat/stream", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                session_id: currentSessionId,
                question,
                model_name: selectedModelId,
                use_web_search: isWebSearchActive
            })
        });
        await ensureOk(response);

        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let fullText = "";
        let badges = "";
        let finished = false;

        const handleEvent = (event) => {
            if (event.type === "meta") {
                if (event.is_fallback) badges += fallbackBadge();
            } else if (event.type === "model_switched") {
                badges += `<div class="fallback-badge switch-badge"><i class="fa-solid fa-bolt"></i>
                    <span>${escapeHtml(event.reason)} ${escapeHtml(t("answered_by", { model: event.switched_model }))}</span></div>`;
            } else if (event.type === "text" || event.type === "reset") {
                fullText = event.type === "reset" ? "" : fullText + event.content;
                const { thinking, answer } = splitThinking(fullText);
                // While streaming, hide the "not found" marker; the final answer replaces it.
                const visible = "NOT_FOUND".startsWith(answer.trim()) ? "" : answer;
                contentDiv.innerHTML = badges + (visible ? renderMarkdown(visible)
                    : `<span class="pending-text">${t(thinking ? "thinking" : "preparing")}</span>`);
                scrollToBottom();
            } else if (event.type === "end") {
                finished = true;
                contentDiv.innerHTML = badges + renderMarkdown(event.answer);
                if (event.thinking) renderThinkingAccordion(contentDiv, event.thinking);
                if (event.context && event.context.length) renderCitations(contentDiv, event.context);
                scrollToBottom();
            } else if (event.type === "error") {
                throw new Error(event.content);
            }
        };

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split("\n\n");
            buffer = events.pop(); // an incomplete event stays in the buffer
            events.filter(e => e.startsWith("data:")).forEach(e => handleEvent(JSON.parse(e.slice(5))));
        }
        if (!finished) throw new Error(t("interrupted"));
    }

    async function handleUpload() {
        const file = inputUpload.files[0];
        inputUpload.value = "";
        if (!file || isBusy) return;
        setBusy(true);
        btnUpload.disabled = true;
        uploadStatus.className = "upload-status";
        uploadStatus.textContent = t("uploading", { name: file.name });
        try {
            const body = new FormData();
            body.append("file", file);
            const response = await api("/api/documents", { method: "POST", body });
            await ensureOk(response);
            const doc = await response.json();
            uploadStatus.textContent = "";
            await loadDocuments();
            modalDocSearch.classList.add("hidden");
            selectedDocPath = doc.path;
            await createNewSession(doc.name, doc.path);
        } catch (e) {
            uploadStatus.className = "upload-status error-text";
            uploadStatus.textContent = errorMessage(e);
        } finally {
            setBusy(false);
            btnUpload.disabled = false;
        }
    }

    function setBusy(busy) {
        isBusy = busy;
        btnSend.disabled = busy;
    }

    async function ensureOk(response) {
        if (response.ok) return;
        const error = await response.json().catch(() => ({}));
        throw new Error(typeof error.detail === "string" ? error.detail : t("server_error", { status: response.status }));
    }

    function errorMessage(e) {
        // fetch() rejects with a TypeError when the server cannot be reached at all.
        if (e instanceof TypeError) {
            checkHealth();
            return t("offline_help");
        }
        return e.message;
    }

    async function checkHealth() {
        let online = false;
        try {
            online = (await api("/api/health", { cache: "no-store" })).ok;
        } catch (e) { /* server is down */ }
        statusDot.classList.toggle("online", online);
        statusText.textContent = t(online ? "online" : "offline");
        offlineBanner.classList.toggle("hidden", online);
        if (online && wasOffline) {
            await Promise.all([loadModels(), loadDocuments(), loadSessions()]);
        }
        wasOffline = !online;
    }

    function showWelcome() {
        currentSessionId = null;
        chatMessages.innerHTML = "";
        chatMessages.appendChild(welcomeScreen);
        activeDocName.textContent = t("select_document");
        updateDocumentButton();
    }

    function updateDocumentButton() {
        selectedDocText.textContent = documents.length ? t("select_document_count", { n: documents.length }) : t("upload_first");
    }

    function createAssistantShell() {
        const row = document.createElement("div");
        row.className = "message-row";
        row.innerHTML = `
            <div class="message-avatar bot-avatar"><i class="fa-solid fa-robot"></i></div>
            <div class="message-content">
                <span class="pending-text">${t("preparing_first")}</span>
            </div>
        `;
        chatMessages.appendChild(row);
        return row;
    }

    function renderMessageBubble(role, content, context = null, isFallback = false) {
        const row = document.createElement("div");
        row.className = "message-row";

        if (role === "user") {
            row.innerHTML = `
                <div class="message-avatar user-avatar"><i class="fa-solid fa-user"></i></div>
                <div class="message-content user-msg">${escapeHtml(content)}</div>
            `;
        } else {
            const fallbackHtml = isFallback ? fallbackBadge() : '';
            const parsedMd = renderMarkdown(content);
            
            row.innerHTML = `
                <div class="message-avatar bot-avatar"><i class="fa-solid fa-robot"></i></div>
                <div class="message-content">${fallbackHtml}${parsedMd}</div>
            `;

            if (context && context.length > 0) {
                renderCitations(row.querySelector(".message-content"), context);
            }
        }

        chatMessages.appendChild(row);
    }

    function sourceLabel(c) {
        return c.page ? t("page", { n: c.page }) : t("section", { n: c.chunk || c.number });
    }

    function renderCitations(container, context) {
        const accordion = document.createElement("div");
        accordion.className = "citation-accordion";
        // Messages stored by older versions have neither numbers nor file names.
        const sources = context.map((c, i) => ({ ...c, number: c.number || i + 1, source: c.source || activeDocName.textContent }));
        const places = [...new Set(sources.map(sourceLabel))].join(", ");

        const header = document.createElement("div");
        header.className = "citation-header";
        header.innerHTML = `
            <span><i class="fa-solid fa-quote-left"></i> ${t("source")}: ${escapeHtml(sources[0].source)} (${escapeHtml(places)})</span>
            <i class="fa-solid fa-chevron-down"></i>
        `;

        const body = document.createElement("div");
        body.className = "citation-body";
        sources.forEach(c => {
            const item = document.createElement("div");
            item.className = "citation-item";
            item.innerHTML = `<strong>[${c.number}] ${escapeHtml(c.source)}, ${escapeHtml(sourceLabel(c))}</strong><br>${escapeHtml(c.content)}`;
            body.appendChild(item);
        });

        header.addEventListener("click", () => accordion.classList.toggle("open"));
        accordion.append(header, body);
        container.appendChild(accordion);
    }

    function renderThinkingAccordion(container, thinkingText) {
        if (!thinkingText || !thinkingText.trim()) return;

        const accordion = document.createElement("div");
        accordion.className = "thinking-accordion";

        const header = document.createElement("div");
        header.className = "thinking-header";
        header.innerHTML = `
            <span><i class="fa-solid fa-brain"></i> ${t("reasoning")}</span>
            <i class="fa-solid fa-chevron-down arrow"></i>
        `;

        const body = document.createElement("div");
        body.className = "thinking-body";
        body.textContent = thinkingText;

        header.addEventListener("click", () => {
            accordion.classList.toggle("open");
        });

        accordion.appendChild(header);
        accordion.appendChild(body);
        container.prepend(accordion);
    }

    function splitThinking(text) {
        if (!text) return { thinking: "", answer: "" };
        
        let thinking = "";
        let answer = text;

        if (text.includes("<think>")) {
            const parts = text.split("</think>");
            if (parts.length > 1) {
                thinking = parts[0].replace("<think>", "").trim();
                answer = parts.slice(1).join("</think>").trim();
            } else {
                thinking = text.replace("<think>", "").trim();
                answer = "";
            }
        } else if (text.includes("Here's a thinking process:") || text.includes("Analyze User Input:")) {
            const lines = text.split("\n");
            let thinkingLines = [];
            let answerLines = [];
            let inThinking = true;

            for (let line of lines) {
                const lTrim = line.trim();
                if (["Here's a thinking process", "Analyze User Input", "Task:", "Check Constraints", "Draft Construction", "Evaluate Context", "Rule ", "Snippet ", "Excerpt ", "Identify Entities"].some(p => lTrim.startsWith(p))) {
                    inThinking = true;
                    thinkingLines.push(line);
                    continue;
                }
                if (inThinking) {
                    if (/^[A-ZÇĞİÖŞÜa-zçğıöşü0-9]/.test(lTrim) && !["Draft", "Constraint", "Prompt", "System", "Rule", "Snippet", "Excerpt", "Process", "Analyze"].some(k => lTrim.includes(k)) && !lTrim.endsWith(":")) {
                        inThinking = false;
                        answerLines.push(line);
                    } else {
                        thinkingLines.push(line);
                    }
                } else {
                    answerLines.push(line);
                }
            }
            thinking = thinkingLines.join("\n").trim();
            answer = answerLines.join("\n").trim();
        }

        return { thinking, answer };
    }

    function scrollToBottom() {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // Answers can repeat text from documents and web pages, so the HTML must be sanitized.
    function renderMarkdown(text) {
        return DOMPurify.sanitize(marked.parse(text || ""));
    }

    function escapeHtml(text) {
        if (!text) return "";
        return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
});
