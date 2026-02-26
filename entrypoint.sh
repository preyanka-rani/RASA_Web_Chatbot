#!/bin/sh

# Remove default nginx config (if any) and start nginx
nginx -t 2>/dev/null && nginx
echo "nginx started"

# Run the Python file
python3 actions/data_fetch.py

# Start Rasa action server in the background
rasa run actions &

# Wait for a few seconds to ensure the action server is up
sleep 15

# Specify the folder path
FOLDER_PATH="models"

# Check if the folder exists
if [ -d "$FOLDER_PATH" ]; then
  # Delete all files in the folder
  rm -f "$FOLDER_PATH"/*
  echo "All files have been deleted from $FOLDER_PATH."
else
  echo "Folder does not exist."
fi

# Train the Rasa model
rasa train

# Start Rasa server with API enabled
rasa run --enable-api &

# Function to start Rasa actions, delete old models, and train the model
run_rasa_tasks() {
  echo "Running Rasa tasks at $(date)"
  # Run the Python file
  python3 actions/data_fetch.py
  # Add any additional Rasa tasks here
}

# Infinite loop to check the time and execute tasks
while true; do
  # Get the current time in Dhaka timezone (Asia/Dhaka) in 24-hour format
  current_time=$(TZ="Asia/Dhaka" date -d "+6 hours" +"%H:%M")
  # echo  "at $current_time Dhaka time"
  # Check if the current time matches 01:00 (1:00 AM in 24-hour format)
  if [ "$current_time" = "01:00" ]; then
    echo "Executing Rasa tasks at $current_time Dhaka time"
    run_rasa_tasks
    # Wait for 65 seconds to avoid repeated execution within the same minute
    sleep 65
  fi
  sleep 1
done