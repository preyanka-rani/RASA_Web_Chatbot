FROM rasa/rasa:3.1.0
# Set environment variable to not prompt for input during installation
ENV PYTHONUNBUFFERED=1
# Copy your custom actions to the container
COPY ./actions /app/actions
# Copy your Rasa model and project files to the container
COPY  --chown=rasa:rasa ./models /app/models
COPY --chown=rasa:rasa  ./data /app/data
COPY --chown=rasa:rasa ./domain.yml /app/domain.yml
COPY --chown=rasa:rasa ./config.yml /app/config.yml
COPY --chown=rasa:rasa ./endpoints.yml /app/endpoints.yml
COPY --chown=rasa:rasa ./credentials.yml /app/credentials.yml
COPY ./ba.db /app/ba.db
# Copy the entrypoint script and set ownership
COPY ./entrypoint.sh /app/entrypoint.sh

# Copy chatbot HTML
COPY ./rasa_chatbot.html /app/rasa_chatbot.html

# Install dependencies as root (default)
COPY ./patch_cors.py /app/patch_cors.py

USER root
RUN apt-get update && apt-get install -y nginx && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir requests bs4 tenacity mysql-connector-python python-dotenv

# Copy nginx config AFTER nginx is installed (so /etc/nginx/conf.d/ exists)
COPY ./nginx.conf /etc/nginx/conf.d/default.conf

# Patch Rasa SocketIO to allow CORS (Rasa 3.1.0 hardcodes cors_allowed_origins=[])
RUN sed -i 's/cors_allowed_origins=\[\]/cors_allowed_origins="*"/' /opt/venv/lib/python3.8/site-packages/rasa/core/channels/socketio.py

# Make the entrypoint script executable
RUN chmod +wrx /app/entrypoint.sh
RUN chmod +wrx /app/models
RUN chmod +wrx /app/data
RUN chmod +wrx /app/domain.yml
RUN chmod +wrx /app/config.yml
RUN chmod +wrx /app/credentials.yml
# Expose ports: 5005 (Rasa), 5055 (actions), 8080 (nginx chatbot UI)
EXPOSE 5005
EXPOSE 5055
EXPOSE 8080

# Set the entrypoint
ENTRYPOINT ["/app/entrypoint.sh"]
