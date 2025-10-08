import asyncio
import json
import websockets
from typing import Dict
from enum import Enum
import tkinter as tk
from tkinter import ttk
from threading import Thread
from queue import Queue

class ResponseType(str, Enum):
    SUCCESS = "success"
    ERROR = "error"

class ActionResponse:
    ActionResponseId = "ActionResponseId"
    def __init__(self, response_type: ResponseType, msg: str):
        self.type = response_type
        self.msg = msg
    def to_json(self):
        return json.dumps({
            "id": self.ActionResponseId,
            "type": self.type,
            "msg": self.msg
        })
    @staticmethod
    def from_json(json_str: str):
        data = json.loads(json_str)
        return ActionResponse(data["type"], data["msg"])

class RelayMessage:
    RelayMessageId = "RelayMessageId"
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
            "id": self.RelayMessageId,
            "date": self.date,
            "from": self.from_client,
            "to": self.to_client,
            "metadata": self.metadata
        })

class ClientConnection:
    def __init__(self, ws: websockets.WebSocketServerProtocol, client_id: str):
        self.ws = ws
        self.client_id = client_id
    async def send(self, message):
        if isinstance(message, bytes):
            await self.ws.send(message)
        else:
            await self.ws.send(message)

class GUI:
    def __init__(self, queue: Queue):
        self.root = tk.Tk()
        self.root.title("Server Relay - Console")
        self.root.iconbitmap("image.ico")
        self.root.geometry("800x600")
        self.queue = queue
        self.log_frame = tk.Frame(self.root, bg="#1e1e1e")
        self.log_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.log_text = tk.Text(self.log_frame, height=30, width=100, bg="#121212", fg="#00ff00", font=("Courier", 10))
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar = ttk.Scrollbar(self.log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=self.scrollbar.set)
        self.update_gui()

    def log(self, message):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def update_gui(self):
        while not self.queue.empty():
            item = self.queue.get()
            self.log(item)
        self.root.after(200, self.update_gui)

    def run(self):
        self.root.mainloop()

class ServerRelay:
    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self.clients: Dict[str, ClientConnection] = {}
        self.queue = Queue()
        self.gui = GUI(self.queue)
        self.loop_thread = Thread(target=self.start_asyncio_loop, daemon=True)
        self.running = True

    def log(self, message):
        self.queue.put(message)

    def start_asyncio_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.run())
        except Exception as e:
            self.queue.put(f"[AsyncLoop] Erreur : {e}")

    async def register_client(self, ws: websockets.WebSocketServerProtocol) -> ClientConnection | None:
        try:
            first_msg = await ws.recv()
            try:
                message_obj = RelayMessage.from_json(first_msg)
            except ValueError as e:
                self.log(f"[Erreur] Premier message invalide : {e}")
                await ws.close()
                return None
            self.log(f"Object reçu: {message_obj.to_json()}")
            client_id = message_obj.from_client
            if not client_id:
                self.log("[Erreur] Aucun 'from' dans le message initial")
                await ws.close()
                return None
            client = ClientConnection(ws, client_id)
            self.clients[client_id] = client
            self.log(f"[+] Client {client_id} connecté.")
            return client
        except Exception as e:
            self.log(f"[Erreur] Impossible d'enregistrer le client : {e}")
            return None

    async def handler(self, ws: websockets.WebSocketServerProtocol):
        client = await self.register_client(ws)
        if client is None:
            return
        client_id = client.client_id
        try:
            async for raw_message in ws:
                if isinstance(raw_message, bytes):
                    self.log(f"[Relay] Données binaires reçues de {client_id}, relayées aux clients WEBSITE_*")
                    for cid, target_client in self.clients.items():
                        if cid.startswith("WEBSITE_"):
                            try:
                                await target_client.send(raw_message)
                            except websockets.ConnectionClosed:
                                self.log(f"[Erreur] Connexion fermée pour {cid}, suppression du client")
                                if cid in self.clients:
                                    del self.clients[cid]
                    continue
                try:
                    message_obj = RelayMessage.from_json(raw_message)
                    self.log(f"[Relay] {client_id} -> {message_obj.to_client} : {message_obj.metadata}")
                    target_id = message_obj.to_client
                    if target_id in self.clients:
                        try:
                            await self.clients[target_id].send(message_obj.to_json())
                        except websockets.ConnectionClosed:
                            self.log(f"[Erreur] Connexion fermée pour {target_id}, suppression du client")
                            if target_id in self.clients:
                                del self.clients[target_id]
                    else:
                        error = ActionResponse(ResponseType.ERROR, f"Erreur: client {target_id} non trouvé")
                        await client.send(error.to_json())
                except ValueError as e:
                    error = ActionResponse(ResponseType.ERROR, f"Erreur parsing: {e}")
                    await client.send(error.to_json())
                except Exception as e:
                    error = ActionResponse(ResponseType.ERROR, f"Erreur inattendue: {e}")
                    await client.send(error.to_json())
        except websockets.ConnectionClosed:
            pass
        finally:
            if client_id in self.clients:
                del self.clients[client_id]
            self.log(f"[-] Client {client_id} déconnecté.")

    async def run(self):
        self.log(f"Serveur relay démarré sur ws://{self.host}:{self.port}")
        async with websockets.serve(self.handler, self.host, self.port, max_size=None):
            await asyncio.Future()

    def start(self):
        self.loop_thread.start()
        self.gui.run()

if __name__ == "__main__":
    try:
        server = ServerRelay()
        server.start()
    except KeyboardInterrupt:
        print("Serveur arrêté manuellement.")