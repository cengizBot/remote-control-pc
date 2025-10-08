# 📊 Remote Control Project

> 🔍 Projet pour contrôler son PC à distance via une interface web client.

---

## 🧰 1. Kit de développement

### 📁 Projets disponibles :

- **📁 server-reply**  
  Contient le serveur WebSocket

- **📁 website**  
  Contient l’interface web PHP client pour contrôler votre PC

- **📁 software**  
  Contient le logiciel pour exécuter les tâches en remote

---

## ⚙️ 2. Fonctionnement

1. **📄 Le client et le logiciel se connectent au serveur remote qui fait office de relais de communication.**

2. **🔁 Depuis l’interface client, vous pouvez contrôler votre PC via des actions telles que la souris ou le clavier.**

---

## ⚙️ 3. Start le projet depuis le code source

1. **Rendez vous a la racine du projet server-reply et software et créez un env virtuel python**
```java
python -m venv .
```
2. **Démarrer l'env**
```java
.\Scripts\activate
```
3. **Installer les dépendances**
```java
pip install -r requirements.txt
```
4. **Start le server websocket depuis server-reply**
```java
python server.py
```
5. **Start le software depuis software**
```java
python client.py
```

6. **Si vous modifiez le code source et souhaitez recréer les exécutables, faites ceci**
```java
# depuis le dossier 📁 software
pyinstaller client.spec      
```
```java
# depuis le dossier 📁 server-reply
pyinstaller server.spec      
```
---

## ⚙️ 4. Executable 

Vous disposer pour chacun d'executable respectif vous les trouverer dans le dossier **📁 dist** pour **📄server-reply** et **📄software**

Concernant l'interface client qui est dans **📁 website** il vous suffit de démarrer un server php dessus ou d'utiliser des applications tels que docker ou wampp pour gérer vos application web

## 🌐 Accès à l’interface client avec Wamp

L’interface client (**📁 website**) est gérée via **Wamp**.  
Un **VirtualHost (vhost)** a été mis en place afin de rendre l’application accessible sur le réseau local.

➡️ Cela signifie que vous pouvez accéder à l’interface depuis un autre appareil (PC, smartphone, tablette) connecté au même réseau en utilisant l’adresse du vhost (ex. `http://<addres_ip_pc>/<nom_projet>`).

[[Voir la vidéo]](assets/demo-software.mp4)
[[Voir la vidéo]](assets/demo-client-interface.mp4)

<img src="assets/demo-software.gif" style="width:100%;" />
<img src="assets/demo-client-interface.gif" style="width:100%;" />
