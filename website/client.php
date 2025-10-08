<!DOCTYPE html>
<html lang="fr">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Client WebSocket</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        #cursorOverlay {
            position: absolute;
            width: 10px;
            height: 10px;
            background: red;
            border-radius: 50%;
            pointer-events: none;
            transform: translate(-50%, -50%);
            z-index: 10;
        }

        .hidden {
            display: none;
        }
    </style>
</head>

<body class="bg-gray-100 text-gray-900 font-sans p-2 sm:p-4">
    <div class="max-w-4xl mx-auto space-y-6">

        <h1 class="text-xl sm:text-2xl font-bold text-center">🌐 Client WebSocket</h1>

        <!-- Connexion -->
        <div class="bg-white p-4 rounded-2xl shadow flex flex-col gap-2">
            <label for="serverUri" class="font-medium">Adresse serveur :</label>
            <div class="flex flex-col sm:flex-row gap-2">
                <input type="text" id="serverUri" value=""
                    class="flex-1 border rounded-xl px-3 py-2 focus:outline-none focus:ring focus:ring-blue-300 w-full">
                <button id="connectBtn"
                    class="px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700 transition w-full sm:w-auto">
                    Se connecter
                </button>
            </div>
        </div>

        <!-- Contrôle -->
        <div class="bg-white p-4 rounded-2xl shadow flex flex-col gap-2">
            <button id="sendBtnPermControlRemoteClient"
                class="px-4 py-2 rounded-xl bg-green-600 text-white hover:bg-green-700 transition w-full">
                🎮 Demander contrôle
            </button>
            <p id="remoteStatus" class="text-sm font-semibold break-words"></p>
        </div>

        <!-- Écran distant -->
        <div class="bg-white p-4 rounded-2xl shadow overflow-auto relative">
            <h2 class="text-lg font-semibold mb-2 text-center">Affichage écran distant :</h2>
            <div style="position: relative; display: inline-block;">
                <img id="remoteScreen"
                    class="border rounded-lg shadow max-w-full h-auto mx-auto object-contain"
                    style="max-height: 70vh;" />
                <div id="cursorOverlay"></div>
            </div>
        </div>

        <!-- Clavier virtuel -->
        <div id="keyboardSection" class="bg-white p-4 rounded-2xl shadow">
            <h3 class="text-lg font-semibold mb-4 text-center">⌨️ Clavier virtuel :</h3>
            <div id="keyboardContainer" class="flex flex-wrap justify-center gap-2"></div>
        </div>

        <!-- Logs -->
        <div class="bg-white p-4 rounded-2xl shadow">
            <h2 class="text-lg font-semibold mb-2 text-center">📜 Logs :</h2>
            <div id="log"
                class="h-60 overflow-y-auto bg-gray-50 border rounded-xl p-2 text-sm font-mono break-words"></div>
        </div>
    </div>

    <script>
        class TYPE_OF_DATA_RECEIVED_ID {
            static ActionResponseId = "ActionResponseId";
            static RelayMessageId = "RelayMessageId";
        }

        class TypeActionFromClient {
            static CLICK = "click";
            static KEYBOARD = "keyboard";
            static MOUSEMOVE = "mousemove";
            static MOUSEDOWN = "mousedown";
            static MOUSEUP = "mouseup";
        }

        class Actions {
            static PERM_SENDING_REMOTE_ACCESS = "permSendingRemoteAccess";
            static CONNECTION_SOCKET_INIT = "connectionSocketInit";
            static PERM_REMOTE_ACCESS_SUCCESS = "permRemoteAccessSuccess";
            static PERM_REMOTE_ACCESS_DENY = "permRemoteAccessDeny";
            static ACTIVITY_REPLY_FROM_SOFTWARE = "activityReplyFromSoftware";
            static ACTIVITY_REPLY_FROM_CLIENT = "activityReplyFromClient";
        }

        class ResponseType {
            static SUCCESS = "success";
            static ERROR = "error";
        }

        class ActionResponse {
            constructor(type, msg) {
                this.id = TYPE_OF_DATA_RECEIVED_ID.ActionResponseId;
                this.type = type;
                this.msg = msg;
            }

            static fromJSON(jsonStr) {
                try {
                    const obj = JSON.parse(jsonStr);
                    return new ActionResponse(obj.type, obj.msg);
                } catch (e) {
                    console.error("Erreur parsing JSON:", e);
                    return null;
                }
            }

            toJSON() {
                return JSON.stringify({
                    id: this.id,
                    type: this.type,
                    msg: this.msg
                });
            }
        }

        class RelayMessage {
            constructor(date, sender, receiver, metadata) {
                this.id = TYPE_OF_DATA_RECEIVED_ID.RelayMessageId;
                this.date = date;
                this.from = sender;
                this.to = receiver;
                this.metadata = metadata;
            }

            static fromJSON(rawMessage) {
                try {
                    const data = JSON.parse(rawMessage);
                    return new RelayMessage(
                        data.date || "",
                        data.from || "",
                        data.to || "",
                        data.metadata || {}
                    );
                } catch (e) {
                    console.error("Erreur parsing JSON:", e);
                    return null;
                }
            }

            toJSON() {
                return JSON.stringify({
                    id: this.id,
                    date: this.date,
                    from: this.from,
                    to: this.to,
                    metadata: this.metadata
                });
            }
        }

        class Client {
            static SOFTWARE = "SOFTWARE";
            static WEBSITE = "WEBSITE";

            constructor(serverUri = "ws://localhost:8765") {
                this.clientId = Client.WEBSITE + "_" + Math.floor(Math.random() * 1000);
                this.serverUri = serverUri;
                this.ws = null;
                this.logElement = document.getElementById("log");
                this.isMouseDown = false;
                this.cursorPosition = {
                    x: 0,
                    y: 0
                };
                this.isMobile = /Mobi|Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
                this.permissionGranted = false;
                // Audio context et file d'attente
                this.audioCtx = new(window.AudioContext || window.webkitAudioContext)();
                this.audioQueue = [];
                this.isPlaying = false;
                this.lastTouchStart = 0; // Pour détecter les taps courts
            }

            log(message) {
                const p = document.createElement("p");
                p.textContent = message;
                this.logElement.appendChild(p);
                this.logElement.scrollTop = this.logElement.scrollHeight;
                console.log(message);
            }

            // Joue le prochain chunk audio
            playNextAudioChunk() {
                if (this.isPlaying || this.audioQueue.length === 0) return;
                this.isPlaying = true;
                const chunk = this.audioQueue.shift(); // Float32Array
                const buffer = this.audioCtx.createBuffer(1, chunk.length, 44100); // Mono, 44.1kHz
                buffer.copyToChannel(chunk, 0);
                const source = this.audioCtx.createBufferSource();
                source.buffer = buffer;
                source.connect(this.audioCtx.destination);
                source.start(0);
                source.onended = () => {
                    this.isPlaying = false;
                    this.playNextAudioChunk(); // Joue le suivant
                };
            }

            updateCursorPosition(x, y, sendToServer = true) {
                const remoteScreen = document.getElementById("remoteScreen");
                const cursorOverlay = document.getElementById("cursorOverlay");
                const rect = remoteScreen.getBoundingClientRect();

                const boundedX = Math.max(0, Math.min(x, rect.width));
                const boundedY = Math.max(0, Math.min(y, rect.height));
                this.cursorPosition = {
                    x: boundedX,
                    y: boundedY
                };

                cursorOverlay.style.left = `${boundedX}px`;
                cursorOverlay.style.top = `${boundedY}px`;

                if (sendToServer && this.ws && this.ws.readyState === WebSocket.OPEN && this.permissionGranted) {
                    const moveData = {
                        x: boundedX,
                        y: boundedY,
                        displayedWidth: rect.width,
                        displayedHeight: rect.height
                    };
                    const message = this.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
                    message.metadata.type = TypeActionFromClient.MOUSEMOVE;
                    message.metadata.moveData = moveData;
                    this.sendTo(message);
                }
            }

            sendKeyEvent(key, eventType) {
                if (this.ws && this.ws.readyState === WebSocket.OPEN && this.permissionGranted) {
                    const message = this.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
                    message.metadata.type = TypeActionFromClient.KEYBOARD;
                    message.metadata.keyData = {
                        type: eventType,
                        key: key
                    };
                    this.sendTo(message);
                }
            }

            sendMouseEvent(eventType, x, y) {
                if (this.ws && this.ws.readyState === WebSocket.OPEN && this.permissionGranted) {
                    const remoteScreen = document.getElementById("remoteScreen");
                    const rect = remoteScreen.getBoundingClientRect();
                    const mouseData = {
                        x: x,
                        y: y,
                        displayedWidth: rect.width,
                        displayedHeight: rect.height
                    };
                    const message = this.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
                    message.metadata.type = eventType;
                    message.metadata.mouseData = mouseData;
                    this.sendTo(message);
                }
            }

            connect() {
                return new Promise((resolve, reject) => {
                    this.log(`[Client-${this.clientId}] Connexion à ${this.serverUri} ...`);
                    this.ws = new WebSocket(this.serverUri);
                    this.ws.binaryType = 'arraybuffer'; // Pour recevoir les binaires comme ArrayBuffer

                    this.ws.onopen = () => {
                        this.log(`[Client-${this.clientId}] Connecté`);
                        const initMessage = this.createMessageObject(Actions.CONNECTION_SOCKET_INIT);
                        this.ws.send(initMessage.toJSON());
                        // Add keyboard listeners here
                        document.addEventListener("keydown", this.handleKeyDown.bind(this));
                        document.addEventListener("keyup", this.handleKeyUp.bind(this));
                        resolve();
                    };

                    this.ws.onerror = (err) => {
                        this.log(`Erreur WebSocket: ${err}`);
                        reject(err);
                    };

                    this.ws.onmessage = (event) => {
                        if (event.data instanceof ArrayBuffer) {
                            const data = new Uint8Array(event.data);
                            const prefix = String.fromCharCode(...data.slice(0, 4)); // 'IMG:' ou 'AUD:'
                            const payload = data.slice(4); // Le reste des données

                            if (prefix === 'IMG:') {
                                // Image
                                const blob = new Blob([payload], {
                                    type: 'image/jpeg'
                                });
                                const imgElement = document.getElementById("remoteScreen");
                                imgElement.src = URL.createObjectURL(blob);
                                this.log("[Client] Image binaire reçue");
                            } else if (prefix === 'AUD:') {
                                // Audio
                                const int16Array = new Int16Array(payload.buffer);
                                const float32Array = new Float32Array(int16Array.length);
                                for (let i = 0; i < int16Array.length; i++) {
                                    float32Array[i] = int16Array[i] / 32768; // Normalise -1 à 1
                                }
                                this.audioQueue.push(float32Array);
                                this.playNextAudioChunk();
                                this.log("[Client] Audio binaire reçu");
                            } else {
                                this.log("[Erreur] Préfixe binaire inconnu");
                            }
                        } else {
                            const data = event.data;
                            this.log(`[Client-${this.clientId}] reçu : ${data}`);
                            let msg = null;
                            try {
                                const whatTypeOfDatareceived = JSON.parse(data);
                                if (whatTypeOfDatareceived?.id) {
                                    switch (whatTypeOfDatareceived.id) {
                                        case TYPE_OF_DATA_RECEIVED_ID.ActionResponseId:
                                            msg = ActionResponse.fromJSON(data);
                                            const statusSuccess = msg.type === ResponseType.SUCCESS;
                                            const emojiStatus = statusSuccess ? "🟢" : "🔴";
                                            const label = statusSuccess ? "SUCCÈS" : "ERREUR";
                                            this.log(`${label} : ${emojiStatus} ${msg.msg}`);
                                            break;

                                        case TYPE_OF_DATA_RECEIVED_ID.RelayMessageId:
                                            msg = RelayMessage.fromJSON(data);
                                            const action = msg.metadata.action;
                                            if (!action) this.log(`Erreur : aucune action trouvée`);
                                            switch (action) {
                                                case Actions.PERM_REMOTE_ACCESS_SUCCESS:
                                                    this.permissionGranted = true;
                                                    this.remoteAccessSuccess();
                                                    break;
                                                case Actions.PERM_REMOTE_ACCESS_DENY:
                                                    this.permissionGranted = false;
                                                    this.remoteAccessDeny();
                                                    break;
                                                case Actions.ACTIVITY_REPLY_FROM_SOFTWARE:
                                                    this.log(`[Info] Message ACTIVITY_REPLY_FROM_SOFTWARE ignoré (image ou audio binaire attendu)`);
                                                    break;
                                            }
                                            break;

                                        default:
                                            this.log(`Erreur: ID inconnu`);
                                    }
                                } else {
                                    this.log(`Erreur: type de data inconnu`);
                                }
                            } catch (e) {
                                this.log(`Erreur parsing JSON: ${e}`);
                            }
                        }
                    };

                    this.ws.onclose = () => {
                        this.log(`[Client-${this.clientId}] déconnecté du serveur`);
                        this.permissionGranted = false;
                        setTimeout(() => this.connect(), 3000);
                    };
                });
            }

            handleKeyDown(event) {
                if (!this.permissionGranted) return;
                const key = event.key.length === 1 ? event.key.toUpperCase() : event.key;
                this.sendKeyEvent(key, "keydown");
            }

            handleKeyUp(event) {
                if (!this.permissionGranted) return;
                const key = event.key.length === 1 ? event.key.toUpperCase() : event.key;
                this.sendKeyEvent(key, "keyup");
            }

            remoteAccessSuccess() {
                this.remoteAccessStatusDom("✅ Accès distant accepté", "green");
                if (!this.isMobile) {
                    document.getElementById("keyboardSection").classList.add("hidden");
                }
                this.log("[Info] Accès distant activé, écoute des entrées clavier.");
            }

            remoteAccessDeny() {
                this.remoteAccessStatusDom("❌ Accès distant refusé", "red");
                this.log("[Info] Accès distant refusé, entrées clavier désactivées.");
            }

            remoteAccessStatusDom(text, color) {
                const statusEl = document.getElementById("remoteStatus");
                statusEl.innerText = text;
                statusEl.style.color = color;
            }

            sendTo(messageObject) {
                if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                    const messageJSON = messageObject.toJSON();
                    this.ws.send(messageJSON);
                    this.log(`[Client-${this.clientId}] envoyé : ${messageJSON}`);
                } else {
                    this.log("WebSocket non connecté");
                }
            }

            getCurrentDate() {
                return new Date().toISOString();
            }

            createMessageObject(action) {
                return new RelayMessage(
                    this.getCurrentDate(),
                    this.clientId,
                    Client.SOFTWARE, {
                        action
                    }
                );
            }
        }

        let client = null;

        document.addEventListener('DOMContentLoaded', () => {
            const input = document.getElementById('serverUri');
            const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            let host = window.location.host;

            if (!host) {
                const host = prompt("Entrez l'adresse ip du pc remote :");
            }
            input.value = `${proto}//${host}:8765`;

            const remoteScreen = document.getElementById("remoteScreen");
            const cursorOverlay = document.getElementById("cursorOverlay");
            let lastMoveTime = 0;
            const throttleDelay = 50;

            cursorOverlay.style.display = 'none';

            remoteScreen.addEventListener("mousemove", function(event) {
                if (!client) return;
                const now = Date.now();
                if (now - lastMoveTime < throttleDelay) return;
                lastMoveTime = now;

                const rect = remoteScreen.getBoundingClientRect();
                const moveX = event.clientX - rect.left;
                const moveY = event.clientY - rect.top;

                cursorOverlay.style.display = 'block';
                client.updateCursorPosition(moveX, moveY, !client.isMouseDown);
            });

            remoteScreen.addEventListener("mousedown", function(event) {
                if (!client || event.button !== 0) return;
                client.isMouseDown = true;

                const rect = remoteScreen.getBoundingClientRect();
                const mouseX = event.clientX - rect.left;
                const mouseY = event.clientY - rect.top;
                client.sendMouseEvent(TypeActionFromClient.MOUSEDOWN, mouseX, mouseY);
            });

            remoteScreen.addEventListener("mousemove", function(event) {
                if (!client || !client.isMouseDown) return;
                const now = Date.now();
                if (now - lastMoveTime < throttleDelay) return;
                lastMoveTime = now;

                const rect = remoteScreen.getBoundingClientRect();
                const moveX = event.clientX - rect.left;
                const moveY = event.clientY - rect.top;
                client.updateCursorPosition(moveX, moveY, true);
            });

            remoteScreen.addEventListener("mouseup", function(event) {
                if (!client || event.button !== 0) return;
                client.isMouseDown = false;

                const rect = remoteScreen.getBoundingClientRect();
                const mouseX = event.clientX - rect.left;
                const mouseY = event.clientY - rect.top;
                client.sendMouseEvent(TypeActionFromClient.MOUSEUP, mouseX, mouseY);
            });

            remoteScreen.addEventListener("mouseleave", function() {
                if (!client) return;
                client.isMouseDown = false;
                cursorOverlay.style.display = 'none';
            });

            // === 📱 Gestion du contrôle tactile ===
            if ('ontouchstart' in window) {
                const remoteScreen = document.getElementById("remoteScreen");
                const cursorOverlay = document.getElementById("cursorOverlay");
                let lastMoveTime = 0;
                const throttleDelay = 50;

                remoteScreen.addEventListener("touchstart", function(event) {
                    if (!client || !client.permissionGranted) return;
                    event.preventDefault();

                    const touch = event.touches[0];
                    const rect = remoteScreen.getBoundingClientRect();
                    const x = touch.clientX - rect.left;
                    const y = touch.clientY - rect.top;

                    client.isMouseDown = true;
                    cursorOverlay.style.display = 'block';
                    client.updateCursorPosition(x, y, false);
                    client.sendMouseEvent(TypeActionFromClient.MOUSEDOWN, x, y);
                });

                remoteScreen.addEventListener("touchmove", function(event) {
                    if (!client || !client.permissionGranted || !client.isMouseDown) return;
                    event.preventDefault();

                    const now = Date.now();
                    if (now - lastMoveTime < throttleDelay) return;
                    lastMoveTime = now;

                    const touch = event.touches[0];
                    const rect = remoteScreen.getBoundingClientRect();
                    const x = touch.clientX - rect.left;
                    const y = touch.clientY - rect.top;

                    client.updateCursorPosition(x, y, true);
                });

                remoteScreen.addEventListener("touchend", function(event) {
                    if (!client || !client.permissionGranted) return;
                    event.preventDefault();

                    const rect = remoteScreen.getBoundingClientRect();
                    const touch = event.changedTouches[0];
                    const x = touch.clientX - rect.left;
                    const y = touch.clientY - rect.top;

                    client.isMouseDown = false;
                    client.sendMouseEvent(TypeActionFromClient.MOUSEUP, x, y);
                    cursorOverlay.style.display = 'none';
                });
            }

        });

        document.getElementById("connectBtn").addEventListener("click", async () => {
            const serverUri = document.getElementById("serverUri").value;
            client = new Client(serverUri);
            await client.connect();
        });

        document.getElementById("sendBtnPermControlRemoteClient").addEventListener("click", () => {
            if (!client) return alert("Connectez-vous d'abord !");
            const messageObject = client.createMessageObject(Actions.PERM_SENDING_REMOTE_ACCESS);
            client.sendTo(messageObject);
        });

        document.getElementById("remoteScreen").addEventListener("click", function(event) {
            if (!client) return;
            const rect = event.target.getBoundingClientRect();
            const clickX = event.clientX - rect.left;
            const clickY = event.clientY - rect.top;
            const clickData = {
                x: clickX,
                y: clickY,
                displayedWidth: rect.width,
                displayedHeight: rect.height
            };
            const message = client.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
            message.metadata.type = TypeActionFromClient.CLICK;
            message.metadata.clickData = clickData;
            client.sendTo(message);
        });

        const keyboardLayout = [
            ["Esc", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "Backspace"],
            ["Tab", "A", "Z", "E", "R", "T", "Y", "U", "I", "O", "P", "Enter"],
            ["Q", "S", "D", "F", "G", "H", "J", "K", "L", "M"],
            ["W", "X", "C", "V", "B", "N"],
            ["Shift", "Ctrl", "Alt", "Space", "Joystick"]
        ];

        function createVirtualKeyboard() {
            const container = document.getElementById("keyboardContainer");
            container.innerHTML = "";

            keyboardLayout.forEach(row => {
                const rowDiv = document.createElement("div");
                rowDiv.className = "flex flex-wrap justify-center gap-2 w-full";

                row.forEach(key => {
                    if (key === "Joystick") {
                        const joystickDiv = document.createElement("div");
                        joystickDiv.className = "grid grid-cols-3 gap-1 bg-gray-300 p-2 rounded-lg";

                        const directions = [{
                                label: "↑",
                                dx: 0,
                                dy: -10
                            },
                            {
                                label: "←",
                                dx: -10,
                                dy: 0
                            },
                            {
                                label: "·",
                                dx: 0,
                                dy: 0
                            },
                            {
                                label: "→",
                                dx: 10,
                                dy: 0
                            },
                            {
                                label: "↓",
                                dx: 0,
                                dy: 10
                            }
                        ];

                        directions.forEach(dir => {
                            const btn = document.createElement("button");
                            btn.textContent = dir.label;
                            btn.className = "px-2 py-1 bg-gray-200 rounded text-sm shadow hover:bg-gray-300 active:bg-gray-400 transition";
                            if (dir.label !== "·") {
                                btn.onmousedown = () => {
                                    if (!client) return;
                                    let intervalId = setInterval(() => {
                                        const newX = client.cursorPosition.x + dir.dx;
                                        const newY = client.cursorPosition.y + dir.dy;
                                        client.updateCursorPosition(newX, newY, true);
                                    }, 100);
                                    btn.onmouseup = btn.onmouseleave = () => clearInterval(intervalId);
                                };
                            }
                            joystickDiv.appendChild(btn);
                        });

                        rowDiv.appendChild(joystickDiv);
                    } else {
                        const btn = document.createElement("button");
                        btn.textContent = key;
                        btn.className = "px-3 py-2 bg-gray-200 rounded-lg text-sm shadow hover:bg-gray-300 active:bg-gray-400 transition";
                        btn.onmousedown = () => {
                            if (!client) return;
                            const message = client.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
                            message.metadata.type = TypeActionFromClient.KEYBOARD;
                            message.metadata.keyData = {
                                type: "keydown",
                                key: key
                            };
                            client.sendTo(message);
                        };
                        btn.onmouseup = () => {
                            if (!client) return;
                            const message = client.createMessageObject(Actions.ACTIVITY_REPLY_FROM_CLIENT);
                            message.metadata.type = TypeActionFromClient.KEYBOARD;
                            message.metadata.keyData = {
                                type: "keyup",
                                key: key
                            };
                            client.sendTo(message);
                        };
                        rowDiv.appendChild(btn);
                    }
                });
                container.appendChild(rowDiv);
            });
        }

        createVirtualKeyboard();
    </script>
</body>

</html>