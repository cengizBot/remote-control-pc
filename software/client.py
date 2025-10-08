import asyncio
import websockets
import json
from datetime import datetime
import tkinter as tk
from tkinter import ttk
from threading import Thread
from queue import Queue
import pyautogui
import mss
import numpy as np
import cv2
from concurrent.futures import ThreadPoolExecutor
import time
import pyaudio

class RelayMessage:
    def __init__(self, date: str, sender: str, receiver: str, metadata: dict):
        self.date = date
        self.from_client = sender
        self.to_client = receiver
        self.metadata = metadata

    @classmethod
    def from_json(cls, raw_message: str):
        try:
            data = json.loads(raw_message)
            return cls(
                date=data.get("date", ""),
                sender=data.get("from", ""),
                receiver=data.get("to", ""),
                metadata=data.get("metadata", {})
            )
        except Exception as e:
            raise ValueError(f"Erreur parsing JSON : {e}")

    def to_json(self):
        return json.dumps({
            "date": self.date,
            "from": self.from_client,
            "to": self.to_client,
            "metadata": self.metadata
        })

class TypeActionFromClient:
    CLICK = "click"
    KEYBOARD = "keyboard"
    MOUSEMOVE = "mousemove"
    MOUSEDOWN = "mousedown"
    MOUSEUP = "mouseup"

class Actions:
    PERM_SENDING_REMOTE_ACCESS = "permSendingRemoteAccess"
    PERM_REMOTE_ACCESS_SUCCESS = "permRemoteAccessSuccess"
    ACTIVITY_REPLY_FROM_SOFTWARE = "activityReplyFromSoftware"
    PERM_REMOTE_ACCESS_DENY = "permRemoteAccessDeny"
    CONNECTION_SOCKET_INIT = "connectionSockerInit"
    ACTIVITY_REPLY_FROM_CLIENT = "activityReplyFromClient"

class Client:
    SOFTWARE = "SOFTWARE"
    MONITOR_USED = 1

    def __init__(self, server_uri: str, queue: Queue):
        self.client_id = Client.SOFTWARE
        self.server_uri = server_uri
        self.ws = None
        self.queue = queue
        self.permission_remote_access = False
        self.running = True
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.p = pyaudio.PyAudio()

    def log(self, message):
        self.queue.put(f"[Client-{self.client_id}] {message}")

    def get_current_date(self):
        return datetime.utcnow().isoformat()

    def create_init_connect_message_object(self):
        return RelayMessage(
            date=self.get_current_date(),
            sender=self.client_id,
            receiver="",
            metadata={"action": Actions.CONNECTION_SOCKET_INIT}
        )

    async def connect(self):
        self.log(f"Connexion à {self.server_uri} ...")
        self.ws = await websockets.connect(
            self.server_uri,
            max_size=None,
            ping_interval=20,
            ping_timeout=20
        )
        init_message = self.create_init_connect_message_object()
        await self.ws.send(init_message.to_json())
        self.log(f"Message d'init envoyé : {init_message.to_json()}")

    async def listen(self):
        try:
            async for msg in self.ws:
                self.log(f"Reçu : {msg}")
                message_obj = RelayMessage.from_json(msg)
                action = message_obj.metadata.get("action", "")
                await self.handle_action(action, message_obj)
        except websockets.ConnectionClosed:
            self.log("Déconnecté du serveur")

    async def handle_action(self, action: str, message_obj: RelayMessage):
        action_map = {
            Actions.PERM_SENDING_REMOTE_ACCESS: self.handle_remote_access,
            Actions.ACTIVITY_REPLY_FROM_CLIENT: self.handle_type_action_activity
        }
        handler = action_map.get(action, self.handle_unknown_action)
        await handler(message_obj)

    async def send_to(self, message_obj: RelayMessage):
        if self.ws is None or self.ws.closed:
            self.log("Erreur : connexion WebSocket fermée.")
            return
        try:
            if "image" in message_obj.metadata and isinstance(message_obj.metadata["image"], bytes):
                await self.ws.send(b'IMG:' + message_obj.metadata["image"])
                self.log(f"Image binaire envoyée à {message_obj.to_client}")
            elif "audio" in message_obj.metadata and isinstance(message_obj.metadata["audio"], bytes):
                await self.ws.send(b'AUD:' + message_obj.metadata["audio"])
                self.log(f"Audio binaire envoyé à {message_obj.to_client}")
            else:
                message_json = message_obj.to_json()
                await self.ws.send(message_json)
                self.log(f"Message envoyé à {message_obj.to_client} : {message_json}")
        except Exception as e:
            self.log(f"Erreur lors de l'envoi : {e}")

    async def handle_remote_access(self, message_obj: RelayMessage):
        self.log(f"Demande d'accès distant : {message_obj.metadata}")
        client_name = message_obj.from_client
        self.queue.put(("remote_access_request", client_name))

    async def handle_type_action_activity(self, message_obj: RelayMessage):
        if not self.permission_remote_access:
            self.log(f"Aucune autorisation trouvée de remote access")
            return
        self.log(f"Demande d'action distant : {message_obj.metadata}")
        type_action = message_obj.metadata.get("type", "")
        action_type_map = {
            TypeActionFromClient.CLICK: self.handle_click_from_client,
            TypeActionFromClient.KEYBOARD: self.handle_keybord_from_client,
            TypeActionFromClient.MOUSEMOVE: self.handle_mousemove_from_client,
            TypeActionFromClient.MOUSEDOWN: self.handle_mousedown_from_client,
            TypeActionFromClient.MOUSEUP: self.handle_mouseup_from_client
        }
        handler = action_type_map.get(type_action, self.handle_unknown_action_type)
        await handler(message_obj)

    async def handle_click_from_client(self, message_obj: RelayMessage):
        self.log(f"Action de click")
        click_data = message_obj.metadata.get("clickData", None)
        if not click_data:
            self.log("Erreur : clickData manquant")
            return
        x = click_data.get("x")
        y = click_data.get("y")
        displayed_width = click_data.get("displayedWidth")
        displayed_height = click_data.get("displayedHeight")
        if None in (x, y, displayed_width, displayed_height):
            self.log("Erreur : coordonnées invalides")
            return
        with mss.mss() as sct:
            monitor = sct.monitors[self.MONITOR_USED]
            real_width = monitor["width"]
            real_height = monitor["height"]
            real_x = int(x * (real_width / displayed_width))
            real_y = int(y * (real_height / displayed_height))
            self.logActionFromClient(f"Click distant réalisé à ({real_x}, {real_y})")
            pyautogui.click(real_x, real_y)

    async def handle_keybord_from_client(self, message_obj: RelayMessage):
        self.log("Action de clavier")
        key_data = message_obj.metadata.get("keyData", None)
        if not key_data:
            self.log("Erreur : keyData manquant")
            return
        event_type = key_data.get("type")
        key = key_data.get("key")
        if not key:
            self.log("Erreur : touche manquante")
            return
        key_map = {
            "Space": "space",
            "Backspace": "backspace",
            "Enter": "enter",
            "Shift": "shift",
            "Ctrl": "ctrl",
            "Alt": "alt",
            "←": "left",
            "→": "right",
            "↑": "up",
            "↓": "down",
            "Esc": "esc",
            "Tab": "tab"
        }
        pyautogui_key = key_map.get(key, key.lower())
        try:
            if event_type == "keydown":
                pyautogui.keyDown(pyautogui_key)
                self.logActionFromClient(f"Touche pressée : {pyautogui_key}")
            elif event_type == "keyup":
                pyautogui.keyUp(pyautogui_key)
                self.logActionFromClient(f"Touche relâchée : {pyautogui_key}")
            else:
                self.log(f"Erreur : type d'événement inconnu {event_type}")
        except Exception as e:
            self.log(f"Erreur lors de la frappe clavier : {e}")

    async def handle_mousemove_from_client(self, message_obj: RelayMessage):
        self.log("Action de déplacement de souris")
        move_data = message_obj.metadata.get("moveData", None)
        if not move_data:
            self.log("Erreur : moveData manquant")
            return
        x = move_data.get("x")
        y = move_data.get("y")
        displayed_width = move_data.get("displayedWidth")
        displayed_height = move_data.get("displayedHeight")
        if None in (x, y, displayed_width, displayed_height):
            self.log("Erreur : coordonnées invalides")
            return
        with mss.mss() as sct:
            monitor = sct.monitors[self.MONITOR_USED]
            real_width = monitor["width"]
            real_height = monitor["height"]
            real_x = int(x * (real_width / displayed_width))
            real_y = int(y * (real_height / displayed_height))
            self.logActionFromClient(f"Déplacement souris à ({real_x}, {real_y})")
            pyautogui.moveTo(real_x, real_y)

    async def handle_mousedown_from_client(self, message_obj: RelayMessage):
        self.log("Action de clic maintenu (mousedown)")
        mouse_data = message_obj.metadata.get("mouseData", None)
        if not mouse_data:
            self.log("Erreur : mouseData manquant")
            return
        x = mouse_data.get("x")
        y = mouse_data.get("y")
        displayed_width = mouse_data.get("displayedWidth")
        displayed_height = mouse_data.get("displayedHeight")
        if None in (x, y, displayed_width, displayed_height):
            self.log("Erreur : coordonnées invalides")
            return
        with mss.mss() as sct:
            monitor = sct.monitors[self.MONITOR_USED]
            real_width = monitor["width"]
            real_height = monitor["height"]
            real_x = int(x * (real_width / displayed_width))
            real_y = int(y * (real_height / displayed_height))
            self.logActionFromClient(f"Clic maintenu à ({real_x}, {real_y})")
            pyautogui.mouseDown(x=real_x, y=real_y)

    async def handle_mouseup_from_client(self, message_obj: RelayMessage):
        self.log("Action de relâchement de clic (mouseup)")
        mouse_data = message_obj.metadata.get("mouseData", None)
        if not mouse_data:
            self.log("Erreur : mouseData manquant")
            return
        x = mouse_data.get("x")
        y = mouse_data.get("y")
        displayed_width = mouse_data.get("displayedWidth")
        displayed_height = mouse_data.get("displayedHeight")
        if None in (x, y, displayed_width, displayed_height):
            self.log("Erreur : coordonnées invalides")
            return
        with mss.mss() as sct:
            monitor = sct.monitors[self.MONITOR_USED]
            real_width = monitor["width"]
            real_height = monitor["height"]
            real_x = int(x * (real_width / displayed_width))
            real_y = int(y * (real_height / displayed_height))
            self.logActionFromClient(f"Relâchement de clic à ({real_x}, {real_y})")
            pyautogui.mouseUp(x=real_x, y=real_y)

    def logActionFromClient(self, msg: str):
        self.log(f"🔘{msg}")

    async def handle_unknown_action(self, message_obj: RelayMessage):
        self.log(f"Action inconnue reçue : {message_obj.metadata}")

    async def handle_unknown_action_type(self, message_obj: RelayMessage):
        self.log(f"Action de type inconnue reçue : {message_obj.metadata}")

    async def send_audio_loop(self, receiver: str):
        self.log("🔴 Démarrage envoi audio avec pyaudio")
        CHUNK = 1024  # Taille des chunks audio
        FORMAT = pyaudio.paInt16  # Format 16-bit
        CHANNELS = 1  # Mono pour simplicité
        RATE = 44100  # Fréquence d'échantillonnage standard
        stream = self.p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)
        try:
            while self.permission_remote_access and self.running:
                def capture_audio():
                    return stream.read(CHUNK)
                audio_chunk = await asyncio.get_running_loop().run_in_executor(self.executor, capture_audio)
                message = RelayMessage(
                    date=self.get_current_date(),
                    sender=self.client_id,
                    receiver=receiver,
                    metadata={"action": Actions.ACTIVITY_REPLY_FROM_SOFTWARE, "audio": audio_chunk}
                )
                await self.send_to(message)
                await asyncio.sleep(0.01)  # Ajuste pour réduire la latence sans surcharger
        except Exception as e:
            self.log(f"Erreur lors de l'envoi audio : {e}")
        finally:
            stream.stop_stream()
            stream.close()

    async def send_screen_loop(self, receiver: str):
        self.log("🔴 Démarrage envoi écran optimisé avec MSS + JPEG binaire")

        # Récupère les monitors une fois, avec une instance temporaire
        with mss.mss() as temp_sct:
            monitors = temp_sct.monitors
            monitor = monitors[self.MONITOR_USED]  # C'est un dict simple, réutilisable

            frame_counter = 0
            while self.permission_remote_access and self.running:
                try:
                    def capture_and_encode():
                        with mss.mss() as sct:  # Crée et initialise mss DANS le thread
                            start_time = time.time()
                            sct_img = sct.grab(monitor)  # grab ici, handles OK
                            img = np.array(sct_img)
                            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                            img = cv2.resize(img, (1280, 720))
                            ret, jpeg = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 100])
                            if not ret:
                                raise ValueError("Erreur encodage JPEG")
                            img_bytes = jpeg.tobytes()
                            self.log(f"Temps d'encodage : {time.time() - start_time:.2f}s")
                            return img_bytes

                    img_bytes = await asyncio.get_running_loop().run_in_executor(self.executor, capture_and_encode)

                    message = RelayMessage(
                        date=self.get_current_date(),
                        sender=self.client_id,
                        receiver=receiver,
                        metadata={"action": Actions.ACTIVITY_REPLY_FROM_SOFTWARE, "image": img_bytes}
                    )
                    await self.send_to(message)
                    frame_counter += 1
                    if frame_counter % 10 == 0:
                        self.log(f"Frame {frame_counter} envoyée")
                    await asyncio.sleep(0.05)
                except Exception as e:
                    self.log(f"Erreur lors de l'envoi d’écran optimisé : {e}")
                    break

    async def run(self):
        await self.connect()
        await self.listen()

    def stop(self):
        self.running = False
        self.p.terminate()
        self.executor.shutdown(wait=False)

class GUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Client Software - Console")
        self.root.iconbitmap("image.ico")
        self.root.geometry("800x600")
        self.queue = Queue()
        self.top_frame = tk.Frame(self.root, bg="#1e1e1e")
        self.top_frame.pack(side=tk.TOP, fill=tk.X, padx=10, pady=10)
        self.server_entry = ttk.Entry(self.top_frame, width=50)
        self.server_entry.insert(0, "ws://localhost:8765")
        self.server_entry.pack(side=tk.LEFT, padx=(0, 5))
        self.connect_button = ttk.Button(self.top_frame, text="Se connecter", command=self.start_client)
        self.connect_button.pack(side=tk.RIGHT)
        self.log_frame = tk.Frame(self.root, bg="#1e1e1e")
        self.log_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.log_text = tk.Text(self.log_frame, height=30, width=100, bg="#121212", fg="#00ff00", font=("Courier", 10))
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar = ttk.Scrollbar(self.log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=self.scrollbar.set)
        self.client = None
        self.loop_thread = None
        self.update_gui()

    def log(self, message):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def start_client(self):
        server_uri = self.server_entry.get()
        self.client = Client(server_uri, self.queue)
        self.loop_thread = Thread(target=self.start_asyncio_loop, daemon=True)
        self.loop_thread.start()

    def start_asyncio_loop(self):
        loop = asyncio.new_event_loop()
        self.loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.client.run())
        except Exception as e:
            self.queue.put(f"[AsyncLoop] Erreur : {e}")

    def handle_remote_access_request(self, client_name):
        modal = tk.Toplevel(self.root)
        modal.title("Demande d'accès distant")
        modal.geometry("400x200")
        modal.configure(bg="#2b2b2b")
        tk.Label(
            modal,
            text=f"Le client '{client_name}' veut se connecter sur votre PC",
            font=("Arial", 12),
            fg="white",
            bg="#2b2b2b",
            wraplength=380,
            justify="center"
        ).pack(pady=20)
        btn_frame = tk.Frame(modal, bg="#2b2b2b")
        btn_frame.pack(pady=10)

        def on_accept():
            self.client.permission_remote_access = True
            self.log(f"[Action] Accès distant accepté pour {client_name}")
            modal.destroy()
            asyncio.run_coroutine_threadsafe(
                self.client.send_to(RelayMessage(
                    date=self.client.get_current_date(),
                    sender=self.client.client_id,
                    receiver=client_name,
                    metadata={"action": Actions.PERM_REMOTE_ACCESS_SUCCESS}
                )),
                self.loop
            )
            asyncio.run_coroutine_threadsafe(
                self.client.send_screen_loop(client_name),
                self.loop
            )
            # TODO decommenter ici
            # asyncio.run_coroutine_threadsafe(
            #     self.client.send_audio_loop(client_name),
            #     self.loop
            # )

        def on_reject():
            self.client.permission_remote_access = False
            self.log(f"[Action] Accès distant refusé pour {client_name}")
            modal.destroy()
            asyncio.run_coroutine_threadsafe(
                self.client.send_to(RelayMessage(
                    date=self.client.get_current_date(),
                    sender=self.client.client_id,
                    receiver=client_name,
                    metadata={"action": Actions.PERM_REMOTE_ACCESS_DENY}
                )),
                self.loop
            )

        tk.Button(btn_frame, text="Oui", bg="#4CAF50", fg="white", width=10, command=on_accept).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="Non", bg="#F44336", fg="white", width=10, command=on_reject).pack(side=tk.RIGHT, padx=10)
        modal.transient(self.root)
        self.root.wait_window(modal)

    def update_gui(self):
        while not self.queue.empty():
            item = self.queue.get()
            if isinstance(item, tuple) and item[0] == "remote_access_request":
                self.handle_remote_access_request(item[1])
            else:
                self.log(item)
        self.root.after(200, self.update_gui)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    gui = GUI()
    gui.run()