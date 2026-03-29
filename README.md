# 🧠 ba_chat_bot

A **Rasa-powered chatbot** integrated with **ba system database** for intelligent responses.  
The project is fully Dockerized and supports automated retraining, custom actions, and frontend webchat integration.  

---

## 📌 Overview

The system is designed to:  
- Fetch fresh data daily from the **ba system**.  
- Auto-generate training files (`nlu.yml`, `domain.yml`, `stories.yml`).  
- Train and update the Rasa model automatically.  
- Run **Rasa Core** and **Action Server** continuously inside Docker.  
- Support **Socket.IO webchat integration** with CORS.  

---

## ⚡ Key Components

### 🔹 `entrypoint.sh`
Automates startup and maintenance inside Docker:  
1. **Run preprocessing script** → Executes `actions/data_fetch.py` to fetch/update data.  
2. **Start Rasa Action Server** → Runs custom actions in the background.  
3. **Delete old models** → Clears the `models/` folder before training.  
4. **Train new model** → Runs `rasa train` to build a fresh model.  
5. **Start Rasa Server** → Launches API-enabled Rasa with CORS for frontend.  
   - Update allowed CORS domain in:  
     ```yaml
     cors_allowed_origins:
       - "https://kb-ml.oss.net.bd/"
     ```
6. **Scheduled tasks** → At **01:00 AM Dhaka time**, reruns `data_fetch.py` (for update with new data and new model).  

---

### 🔹 `actions/data_fetch.py`  
- Fetches **new data from ba system database** through **InsightDB API**.  
- Stores fetched data into **`ba.db` (SQLite database)**.  
- Auto-generates:  
  - `nlu.yml`  
  - `domain.yml`  
  - `stories.yml`  
- Handles API integration, data storage, and training file generation.  

---

### 🔹 `actions/actions.py`  
- Contains all **custom logic and functionalities** for the chatbot.  
- Extendable to include new business rules and database interactions.  

---

### 🔹 `credentials.yml`  
Defines chatbot communication channels and CORS configuration.  

Example Socket.IO configuration:  
```yaml
socketio:
  user_message_evt: "user_uttered"   # Event when user sends a message
  bot_message_evt: "bot_uttered"     # Event when bot responds
  session_persistence: true          # Persist sessions across conversations
  cors_allowed_origins:
    - "https://kb-ml.oss.net.bd/"
```
## Database Configuration
Add DB credentials through .env or directly in docker-compose.yml:
```yaml
environment:
  - DATABASE_HOST=10.10.100.39
  - DATABASE_PORT=3307
  - DATABASE_USER=chatbot-user
  - DATABASE_PASSWORD=E4Lds0kuFZrtTbi
  - DATABASE_NAME=chatbotdb

```
## rasa_chatbot.html
Example frontend integration using Rasa Webchat:
``` html
<!DOCTYPE html>
<html lang="en">
<head>
    <style>
        /* Hide input field if bot is read-only */
        .rw-new-message {
            display: none;
        }
    </style>
    <script>
        !(function () {
            sessionStorage.clear();
            let e = document.createElement("script"),
                t = document.head || document.getElementsByTagName("head")[0];
            e.src = "https://cdn.jsdelivr.net/npm/rasa-webchat/lib/index.js";
            e.async = true;
            e.onload = () => {
                window.WebChat.default({
                    initPayload: '/initial',
                    customData: { language: "en" },
                    socketUrl: "https://kb-ml.oss.net.bd/",
                    socketPath: "/socket.io/",
                    title: "Chat with us!",
                    subtitle: "We're here to help",
                    showCloseButton: true,
                    params: { storage: "session" }
                }, null);
            };
            t.insertBefore(e, t.firstChild);
        })();
    </script>
</head>
<body>
</body>
</html>

```
Replace https://kb-ml.oss.net.bd/ with your frontend domain.

## 🚀 Getting Started

### 1 Clone the repository
``` bash
    git clone https://codelab.ba-systems.com/ml/ba_chat_bot.git
    cd ba_chat_bot

```
### 2 Build and start services
```bash
docker-compose up --build -d
```
### Integrate frontend
Use rasa_chatbot.html snippet in your web application.


http://localhost:7900/rasa_chatbot.html
