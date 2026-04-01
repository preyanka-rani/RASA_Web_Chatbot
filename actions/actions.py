# import mysql.connector
import sqlite3
from rasa_sdk import Action
from typing import List, Dict, Text, Any
from collections import defaultdict
import json
import yaml
import re
from rasa_sdk.executor import CollectingDispatcher
import os
from rasa_sdk import Action, Tracker
from rasa_sdk.events import SlotSet
from bs4 import BeautifulSoup
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
# import schedule
import time
import requests

# Load environment variables from .env file
load_dotenv()


DB_HOST = os.getenv("DATABASE_HOST", "")
DB_PORT = os.getenv("DATABASE_PORT", "")
DB_USER = os.getenv("DATABASE_USER", "")
DB_PASSWORD = os.getenv("DATABASE_PASSWORD", "")
DB_NAME = os.getenv("DATABASE_NAME", "")

def get_db_connection():
    try:
        connection = mysql.connector.connect(
            host=DB_HOST,
            port=int(DB_PORT),  # Ensure this is an integer
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME
        )
        # Create a cursor to interact with the database
        cursor = connection.cursor()

        # SQL query to create the table if it doesn't exist
        create_table_query = """
        CREATE TABLE IF NOT EXISTS chatbot_session_info (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id VARCHAR(255) NOT NULL,
            user_query TEXT NOT NULL,
            query_intent VARCHAR(255) NOT NULL,
            query_response TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """

        # Execute the create table query
        cursor.execute(create_table_query)
        print("Table 'chatbot_session_info' created or already exists.")
        return connection
    except mysql.connector.Error as err:
        print(f"Warning: Could not connect to database: {err}")
        return None


DB_CONFIG = 'ba.db'


def _clean_text_line(line: str) -> str:
    return re.sub(r"\s+", " ", line or "").strip()


def _format_service_content(raw_text: str) -> str:
    """Normalize service content so headings, bullets, and paragraphs render cleanly in chat."""
    if not raw_text:
        return ""

    lines = raw_text.replace("\r\n", "\n").split("\n")
    formatted = []
    previous_blank = False

    for line in lines:
        current = _clean_text_line(line)
        if not current:
            if not previous_blank and formatted:
                formatted.append("")
            previous_blank = True
            continue

        if current.startswith("-"):
            current = f"- {_clean_text_line(current[1:])}"
        elif current.startswith("•"):
            current = f"- {_clean_text_line(current[1:])}"

        if current.endswith(":") and formatted and formatted[-1] != "":
            formatted.append("")

        formatted.append(current)
        previous_blank = False

    while formatted and formatted[-1] == "":
        formatted.pop()

    return "\n".join(formatted)


def _chunk_text(text: str, max_chars: int = 900) -> List[str]:
    """Split long content by paragraph into chat-friendly chunks."""
    if not text:
        return []

    def _split_long_paragraph(paragraph: str, limit: int) -> List[str]:
        """Split a long paragraph without cutting words mid-way."""
        chunks: List[str] = []
        remaining = paragraph.strip()

        while len(remaining) > limit:
            window = remaining[:limit + 1]

            # Prefer sentence boundary, then line break, then whitespace.
            cut = max(window.rfind('. '), window.rfind('? '), window.rfind('! '))
            if cut != -1 and cut >= int(limit * 0.55):
                part = remaining[:cut + 1].strip()
            else:
                cut = window.rfind('\n')
                if cut != -1 and cut >= int(limit * 0.55):
                    part = remaining[:cut].strip()
                else:
                    cut = window.rfind(' ')
                    if cut == -1 or cut < int(limit * 0.4):
                        cut = limit
                    part = remaining[:cut].strip()

            if part:
                chunks.append(part)
            remaining = remaining[len(part):].lstrip()

        if remaining:
            chunks.append(remaining)
        return chunks

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: List[str] = []
    current = ""

    for paragraph in paragraphs:
        candidate = paragraph if not current else f"{current}\n\n{paragraph}"
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            current = ""

        if len(paragraph) <= max_chars:
            current = paragraph
        else:
            chunks.extend(_split_long_paragraph(paragraph, max_chars))

    if current:
        chunks.append(current)

    return chunks


def _strip_leading_numbering(text: str) -> str:
    """Remove leading numeric prefixes like '1.' or '2)' from list text."""
    if not text:
        return ""
    return re.sub(r"^\s*\d+[\.)]\s*", "", text).strip()

class ActionFetchInitialSuggestions(Action):
    def name(self):
        return "action_fetch_initial_suggestions"

    def run(self, dispatcher: CollectingDispatcher, tracker, domain):
        # Initial suggestions for new users
        buttons = [
            {"title": "Career", "payload": "/Career"},
            {"title": "Contact Us", "payload": "/Contact Us"},
            {"title": "About Us", "payload": "/About Us"},
            {"title": "Products", "payload": "/Products"},
            {"title": "Services", "payload": "/Services"},
            {"title": "Our Clients", "payload": "/Our Clients"},
            {"title": "Partnership & Collaboration", "payload": "/Partnership_and_Collaboration"}
        ]

        # Send initial message with suggestions
        dispatcher.utter_message(
            text="Welcome! How can I assist you today? Here are some options",
            buttons=buttons
        )
        
        return []


class FetchResponseFromDB(Action):
    def name(self):
        return "action_fetch_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text
        response_text_short = ""
        response_text_remaining = ""
        # print(user_intent)

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                # Keep full client listing visible without redundant "See More".
                if user_intent == "Our Clients":
                    response_text_short = response_text
                    response_text_remaining = None
                    dispatcher.utter_message(text=f"{response_text_short}")
                # Split long response_text and keep only true remaining content.
                elif len(response_text) > 200:
                    response_text_short = response_text[:150]
                    response_text_remaining = response_text[150:]
                    dispatcher.utter_message(text=f"{response_text_short}...")
                else:
                    response_text_short = response_text
                    response_text_remaining = None
                    dispatcher.utter_message(text=f"{response_text_short}")

                
                
                # Check if there's additional text to show
                if response_text_remaining:
                    See_more_buttons=[
                            {"title": "See More", "payload": "/see_more_products_des"},
                            ]
                    if suggestions_json:
                        suggestions = json.loads(suggestions_json)
                        buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                        See_more_buttons.extend(buttons)
                        dispatcher.utter_message(
                            text="Need more information? Click below!", buttons=See_more_buttons)
                        # Store the remaining response in a slot for retrieval in a new action
                        return [SlotSet("response_text_remaining", response_text_remaining), SlotSet("user_products_slot", buttons[0]['title'])]
                else:
                    if suggestions_json:
                        suggestions = json.loads(suggestions_json)
                        # Only Back and Home buttons if no remaining text
                        dispatcher.utter_message(
                            text="Need to go back or start something new?",
                            buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                        )
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )                

            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():
                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()
            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    
# Additional action to handle "see more"
class ShowRemainingProductsText(Action):
    def name(self):
        return "action_show_products_des_remaining_text"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        # user_intent = tracker.get_intent_of_latest_message()

        # print("action_show_products_des_remaining_text",user_intent)
        # Retrieve remaining text from slot
        remaining_text = tracker.get_slot("response_text_remaining")
        products = tracker.get_slot("user_products_slot")
        if remaining_text:
            dispatcher.utter_message(text=remaining_text)
            # Only Back and Home buttons if no remaining text
            dispatcher.utter_message(
                text="Need to go back or start something new?",
                buttons=[
                    {"title": "Back", "payload": f"/{products}"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )
        else:
            dispatcher.utter_message(text="There's no more information to show.")
            # Only Back and Home buttons if no remaining text
            dispatcher.utter_message(
                text="Need to go back or start something new?",
                buttons=[
                    {"title": "Back", "payload": "/Products"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )

        # Clear the slot after displaying
        return [SlotSet("response_text_remaining", None)]

    
class FetchCareerResponse(Action):
    def name(self):
        return "Career_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()# Get the latest intent
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text
        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table based on latest intent
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                # Seperate response text, suggestions from result
                response_text, suggestions_json = result

                if response_text != '':
                    dispatcher.utter_message(text="Business Automation Ltd places great emphasis on attracting and developing the best available talent. Our people are not only our greatest asset but also our biggest competitive advantage.")
                    # Send suggestions if available
                    if suggestions_json:
                        suggestions = json.loads(suggestions_json)  # Convert back to list

                        buttons = [{"title":' '.join(word.capitalize() for word in suggestion.split('_')), "payload": f"/{suggestion}"} for suggestion in suggestions]
                        buttons.extend([
                            {"title": "Back", "payload": "/Home"},
                            {"title": "Home", "payload": "/Home"}
                        ])
                        dispatcher.utter_message(text="Please choose what you'd like to explore next:", buttons=buttons)
                #Execute this block if there don't have any job circular or internship
                else:
                    dispatcher.utter_message(text="Thank you for your interest! At the moment, we don’t have any open job positions or internship opportunities. Please check back with us in the future!")
                    query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
                    cursor.execute(query, ("Subscribe Job Announcement",))
                    Subscribe_result = cursor.fetchone()
                    if Subscribe_result:
                        # Seperate response text, suggestions from result
                        response_text, suggestions_json = Subscribe_result
                        # Parse HTML response
                        soup = BeautifulSoup(response_text, "html.parser")
                        # If there are links, turn them into Hyperlinks
                        links = soup.find_all("a")
                        hyperlinks = []
                        for idx, link in enumerate(links):
                            job_title = link.get_text()  # Get the job title text
                            job_url = link['href']  # Get the URL
                            hyperlink = f"[{job_title}]({job_url})\n"  # Markdown format for clickable links
                            hyperlinks.append(hyperlink)

                        # Combine all hyperlinks in the response text
                        hyperlink_response = "\n".join(hyperlinks)

                        # Send the response text with hyperlinks
                        dispatcher.utter_message(text=f"Would you like to stay updated with the latest job announcements? {hyperlink_response}")
                        # Send suggestions if available
                        if suggestions_json:
                            suggestions = json.loads(suggestions_json)
                            buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                            dispatcher.utter_message(text="Start something new", buttons=buttons)

            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )  
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():
                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()

            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchCircularResponse(Action):
    def name(self):
        return "Circular_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message() #Get the latest intent
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text
        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()

            # Fetch the response and suggestions from the 'nlu_training_data' table based on latest intent
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                #Get response text and suggestions from result
                response_text, suggestions_json = result
                response_text = json.loads(response_text)  
                if response_text[0] != 'NAN':
                    for text in response_text:                       
                        # Parse HTML response
                        soup = BeautifulSoup(text, "html.parser")

                        # Keep only valid links; API sometimes returns null URLs
                        links = soup.find_all("a", href=True)
                        hyperlinks = []
                        for idx, link in enumerate(links):
                            job_title = link.get_text()  # Get the job title text
                            job_url = (link.get('href') or '').strip()
                            if job_url and job_url.lower() not in ('none', 'null', '#'):
                                hyperlink = f"[View Details]({job_url})\n"  # Markdown format for clickable links
                                hyperlinks.append(hyperlink)

                        # Show title only (bold), no description snippet.
                        display_title = None
                        first_link = soup.find("a", href=True)
                        if first_link and first_link.get_text(strip=True):
                            display_title = first_link.get_text(strip=True)

                        if not display_title:
                            # Fallback when anchor is not available in content.
                            plain_lines = [ln.strip() for ln in soup.get_text(separator="\n", strip=True).split("\n") if ln.strip()]
                            if plain_lines:
                                display_title = plain_lines[0]

                        if display_title:
                            dispatcher.utter_message(text=f"**{display_title}**")

                        # Show clickable details link only when valid URL exists
                        if hyperlinks:
                            hyperlink_response = "\n".join(hyperlinks)
                            dispatcher.utter_message(text=f"{hyperlink_response}")
                else:
                    if user_intent == 'internship':
                        dispatcher.utter_message(text="Currently, we don't have any internship opportunities available.")
                    elif user_intent =='job_circular':
                        dispatcher.utter_message(text="Currently, We don't have any job opportunities available.")

                Career_buttons = [
                    {"title": "Back", "payload": "/Career"},
                    {"title": "Home", "payload": "/Home"}
                ]
                dispatcher.utter_message(text="Need to go back or start something new?", buttons=Career_buttons)
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )  
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():

                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []


class FetchCareerDetailsResponse(Action):
    """Handles career sub-sections: Hiring Process, Perks & Benefits, Our Culture"""
    def name(self):
        return "Career_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')
        session_id = tracker.sender_id
        connection = None
        response_text = ""

        try:
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result

                response_text_list = response_text.split('\n\n')
                if len(response_text_list) > 5:
                    response_text_short = '\n\n'.join(response_text_list[:5])
                    response_text_remaining = '\n\n'.join(response_text_list[5:])
                else:
                    response_text_short = response_text
                    response_text_remaining = None

                dispatcher.utter_message(text=f"{response_text_short}")

                Career_back_buttons = [{"title": "Back", "payload": "/Career"}, {"title": "Home", "payload": "/Home"}]
                see_more_button = [{"title": "See More", "payload": "/see_more_example"}]

                if response_text_remaining:
                    see_more_button.extend(Career_back_buttons)
                    dispatcher.utter_message(text="Need more information? Click below!", buttons=see_more_button)
                    return [SlotSet("remaining_example", response_text_remaining), SlotSet("back_button", "Career")]
                else:
                    dispatcher.utter_message(text="Need to go back or start something new?", buttons=Career_back_buttons)
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons=[{"title": 'Home', "payload": "/Home"}]
                )

            conn = None
            try:
                conn = get_db_connection()
                if conn and conn.is_connected():
                    cursor = conn.cursor()
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
                    conn.commit()
            except Error as e:
                print(f"Error while connecting to MySQL: {e}")
            finally:
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()

        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []


class FetchPartnershipCollaborationResponse(Action):
    def name(self):
        return "Partnership_and_Collaboration_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')
        session_id = tracker.sender_id
        connection = None
        response_text = ""

        try:
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            cursor.execute("SELECT text FROM nlu_training_data WHERE intent = ?", ("Partnership_and_Collaboration",))
            result = cursor.fetchone()

            if result and result[0]:
                response_text = result[0]
                formatted = _format_service_content(response_text)
                # Keep first response larger so user gets more context immediately.
                chunks = _chunk_text(formatted, max_chars=1500)

                if chunks:
                    dispatcher.utter_message(text=chunks[0])

                if len(chunks) > 1:
                    remaining = "\n\n".join(chunks[1:])
                    buttons = [
                        {"title": "See More", "payload": "/see_more_example"},
                        {"title": "Contact Us", "payload": "/Contact Us"},
                        {"title": "Home", "payload": "/Home"}
                    ]
                    dispatcher.utter_message(text="Explore more Partnership & Collaboration details:", buttons=buttons)
                    return [SlotSet("remaining_example", remaining), SlotSet("back_button", "Partnership_and_Collaboration")]

                dispatcher.utter_message(
                    text="Would you like to continue with another option?",
                    buttons=[
                        {"title": "Contact Us", "payload": "/Contact Us"},
                        {"title": "Home", "payload": "/Home"}
                    ]
                )
            else:
                dispatcher.utter_message(text="Partnership & Collaboration information is currently being updated.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons=[{"title": "Home", "payload": "/Home"}]
                )

            conn = None
            try:
                conn = get_db_connection()
                if conn and conn.is_connected():
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at) VALUES (%s, %s, %s, %s, NOW())",
                        (session_id, user_query, user_intent, (response_text or "")[:500])
                    )
                    conn.commit()
            except Error as e:
                print(f"MySQL log error: {e}")
            finally:
                if conn and conn.is_connected():
                    cur.close()
                    conn.close()

        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []


class FetchContactUsResponse(Action):
    def name(self):
        return "contact_us_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text
        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                # Send suggestions if available
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  # Convert back to list
                    buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    dispatcher.utter_message(text="Select the locations that match your preferences from the options below", buttons=buttons)
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():
 

                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    
class FetchContactDetailsResponse(Action):
    def name(self):
        return "contact_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                dispatcher.utter_message(text=response_text)
                # -----------------------------Back To Contact Us------------------------
                Contact_back_buttons = [{"title": "Back", "payload": "/Contact Us"}]
                
                
                # -----------------------------Back To The Career Suggestions------------------------
                
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  # Convert back to list
                    buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    Contact_back_buttons.extend(buttons)
                    dispatcher.utter_message(text="Need to go back or start something new?", buttons=Contact_back_buttons)
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():


                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    


class FetchAboutsUsResponse(Action):
    def name(self):
        return "about_us_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                #shwo the overview of bussiness automations
                dispatcher.utter_message(text="""Business Automation Ltd. is a pioneering ITES company in Bangladesh with both a local and global footprint. 
                                         It has over 25 years of experience under its belt with more than 300 clients. We offers one stop service system, customer management services, data analysis, IT service delivery, device integration etc.""")
                # -----------------------------Back To The About us------------------------
                about_us_home_buttons = [{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The About us------------------------
            #     if suggestions_json:
            #         suggestions = json.loads(suggestions_json)  # Convert back to list
            #         buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
            #         buttons.extend(about_us_home_buttons)
            #         dispatcher.utter_message(text="Discover more about our company by exploring the options below.", buttons=buttons)
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)
                    initial_buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions[:5]]
                    
                    # Additional "See More" button if there are more than 5 suggestions
                    if len(suggestions) > 5:
                        see_more_button = [{"title": "See More", "payload": "/see_more_buttons"}]
                        initial_buttons.extend(see_more_button)
                    
                    initial_buttons.extend(about_us_home_buttons)
                    dispatcher.utter_message(text=f"Discover more details {user_intent}", buttons=initial_buttons)
                
                # Store additional buttons in a slot if necessary
                if len(suggestions) > 5:
                    remaining_buttons = [suggestion for suggestion in suggestions[5:]]
                    # remaining_buttons.extend(Solutions_Back_home_buttons)
                    remaining_buttons = ','.join(remaining_buttons)
                    return [SlotSet("remaining_buttons", remaining_buttons),SlotSet("back_button",None)]
                       
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )           
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():
                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchAboutsUsDetailsResponse(Action):
    def name(self):
        return "about_us_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result

                response_text_list =  response_text.split('\n\n')            
                # Split response_text into first 150 characters and the remaining
                if len(response_text_list)>5:
                    response_text_short = '\n\n'.join(response_text_list[:5])
                    response_text_remaining = '\n\n'.join(response_text_list[5:])
                else:
                    response_text_short = response_text
                    response_text_remaining = None

                # dispatcher.utter_message(text=f"{response_text_short}...")
                dispatcher.utter_message(text=f"The pieces of {user_intent} information are \n\n{response_text_short}")

                # -----------------------------Back To The About Us------------------------
                About_back_home_buttons = [{"title": "Back", "payload": "/About Us"},{"title": "Home", "payload": "/Home"}]
                see_more_button= [{"title": "See More", "payload": "/see_more_example"}]
                # -----------------------------Back To The About Us------------------------
                
                # Check if there's additional text to show
                if response_text_remaining:
                    if suggestions_json:
                        see_more_button.extend(About_back_home_buttons)
                        dispatcher.utter_message(text="Need more information? Click below!", buttons=see_more_button)

                    # Store the remaining response in a slot for retrieval in a new action
                    return [SlotSet("remaining_example", response_text_remaining),SlotSet("back_button", 'About Us')]
                else:
                    # Only Back and Home buttons if no remaining text
                    if suggestions_json:
                        dispatcher.utter_message(text="Need to go back or start something new?", buttons=About_back_home_buttons)

            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():

                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    
class FetchClientsResponse(Action):
    def name(self):
        return "Clients_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                dispatcher.utter_message(text="""We're proud to have established relationships with numerous clients in all industries including government, bank, Hospital, telecom & others in the local and international market.""")
                # -----------------------------Back To The About us------------------------
                Clients_back_home_buttons = [{"title": "Back", "payload": "/About Us"},{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The About us------------------------
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  # Convert back to list
                    buttons = [
                                {"title": suggestion, "payload": f"/{suggestion}"}
                                for suggestion in suggestions if suggestion != "Others Clients"
                            ]

                    buttons.extend(Clients_back_home_buttons)
                    dispatcher.utter_message(text="Discover more about clients or Need to go back or start something new?", buttons=buttons)
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():

                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    
class FetchClientsDetailsResponse(Action):
    def name(self):
        return "Clients_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result

                response_text_list =  response_text.split('\n\n')            
                # Split response_text into first 150 characters and the remaining
                if len(response_text_list)>8:
                    response_text_short = '\n\n'.join(response_text_list[:8])
                    response_text_remaining = '\n\n'.join(response_text_list[8:])
                else:
                    response_text_short = response_text
                    response_text_remaining = None

                # dispatcher.utter_message(text=f"{response_text_short}...")
                dispatcher.utter_message(text=f"The {user_intent} are: \n\n{response_text_short}")




                # -----------------------------Back To The Clients------------------------
                Clients_back_home_buttons = [{"title": "Back", "payload": "/Clients"}]
                see_more_button= [{"title": "See More", "payload": "/see_more_example"}]
                # -----------------------------Back To The Clients------------------------
                
                # Check if there's additional text to show
                if response_text_remaining:
                    if suggestions_json:
                        suggestions = json.loads(suggestions_json)  # Convert back to list
                        buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                        see_more_button.extend(Clients_back_home_buttons)
                        see_more_button.extend(buttons)
                        dispatcher.utter_message(text="Need more information? Click below!", buttons=see_more_button)

                    # Store the remaining response in a slot for retrieval in a new action
                    return [SlotSet("remaining_example", response_text_remaining),SlotSet("back_button", 'Clients')]
                else:
                    # Only Back and Home buttons if no remaining text
                    if suggestions_json:
                        suggestions = json.loads(suggestions_json)  # Convert back to list
                        buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                        Clients_back_home_buttons.extend(buttons)
                        dispatcher.utter_message(text="Need to go back or start something new?", buttons=Clients_back_home_buttons)

            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():


                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchProductsResponse(Action):
    def name(self):
        return "Products_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')
        session_id = tracker.sender_id
        connection = None
        response_text = ""

        try:
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()

            # Get product names from product_details table
            cursor.execute("SELECT product_name, title, subtitle FROM product_details ORDER BY id")
            products = cursor.fetchall()

            if products:
                # Build a nice intro message
                product_intro = " *Our Products*\n\nWe offer a diverse range of innovative technology solutions. Choose a product to learn more:"
                dispatcher.utter_message(text=product_intro)
                response_text = product_intro

                # Create buttons for all products
                buttons = []
                for p_name, p_title, p_subtitle in products:
                    btn_label = p_name
                    buttons.append({"title": btn_label, "payload": f"/{p_name}"})

                buttons.append({"title": " Home", "payload": "/Home"})
                dispatcher.utter_message(
                    text="Select a product to explore:",
                    buttons=buttons
                )
            else:
                dispatcher.utter_message(text="No products found at the moment.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons=[{"title": "Home", "payload": "/Home"}]
                )

            # Log to MySQL
            conn = None
            try:
                conn = get_db_connection()
                if conn and conn.is_connected():
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at) VALUES (%s, %s, %s, %s, NOW())",
                        (session_id, user_query, user_intent, response_text)
                    )
                    conn.commit()
            except Error as e:
                print(f"MySQL log error: {e}")
            finally:
                if conn and conn.is_connected():
                    cur.close()
                    conn.close()

        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchProductsDetailsResponse(Action):
    def name(self):
        return "Products_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')
        session_id = tracker.sender_id
        connection = None
        response_text = ""

        try:
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()

            # Fetch rich product details
            cursor.execute(
                "SELECT title, subtitle, description, features, modules, highlights, ideal_for, how_it_works, benefits, extra_info FROM product_details WHERE product_name = ?",
                (user_intent,)
            )
            result = cursor.fetchone()

            if result:
                title, subtitle, description, features_json, modules_json, highlights_json, ideal_for_json, how_it_works_json, benefits_json, extra_info_json = result

                # Parse JSON fields
                features = json.loads(features_json) if features_json else []
                modules = json.loads(modules_json) if modules_json else []
                highlights = json.loads(highlights_json) if highlights_json else []
                ideal_for = json.loads(ideal_for_json) if ideal_for_json else []
                how_it_works = json.loads(how_it_works_json) if how_it_works_json else []
                benefits = json.loads(benefits_json) if benefits_json else []
                extra_info = json.loads(extra_info_json) if extra_info_json else []

                # ---- Message 1: Title + Description ----
                msg1 = f" *{title}*"
                if subtitle:
                    msg1 += f"\n_{subtitle}_"
                if description:
                    # Keep full description for Digital Corporate Banking; trim others.
                    if user_intent in ["Digital Corporate Banking", "QueuePro"]:
                        desc_display = description
                    else:
                        desc_display = description[:500] + "..." if len(description) > 500 else description
                    msg1 += f"\n\n{desc_display}"
                dispatcher.utter_message(text=msg1)
                response_text = msg1

                # ---- Message 2: Features (if available) ----
                if features:
                    feat_msg = " *Key Features:*\n"
                    feature_limit = len(features) if user_intent == "Digital Corporate Banking" else 10
                    for i, feat in enumerate(features[:feature_limit], 1):
                        ft = feat.get('title', '') if isinstance(feat, dict) else str(feat)
                        fd = feat.get('description', '') if isinstance(feat, dict) else ''
                        if fd and len(fd) > 0:
                            feat_msg += f"\n{i}. *{ft}*\n   {fd[:150]}"
                        else:
                            feat_msg += f"\n{i}. {ft}"
                    if len(features) > feature_limit:
                        feat_msg += f"\n\n...and {len(features) - feature_limit} more features"
                    dispatcher.utter_message(text=feat_msg)

                # ---- Message 3: Modules (if available) ----
                if modules:
                    mod_msg = " *Modules:*\n"
                    for m in modules:
                        mod_msg += f"\n• {m}"
                    dispatcher.utter_message(text=mod_msg)

                # ---- Message 4: Highlights (if available) ----
                if highlights:
                    hi_msg = " *Highlights:*\n"
                    for h in highlights:
                        hi_msg += f"\n• {h}"
                    dispatcher.utter_message(text=hi_msg)

                # ---- Message 5: How It Works (if available) ----
                if how_it_works:
                    hw_msg = " *How It Works:*\n"
                    for i, step in enumerate(how_it_works, 1):
                        clean_step = _strip_leading_numbering(step)
                        hw_msg += f"\n{i}. {clean_step}"
                    dispatcher.utter_message(text=hw_msg)

                # ---- Message 6: Benefits / Why Choose (if available) ----
                if benefits:
                    ben_msg = " *Why Choose This:*\n"
                    for b in benefits[:6]:
                        bt = b.get('title', '') if isinstance(b, dict) else str(b)
                        bd = b.get('description', '') if isinstance(b, dict) else ''
                        if bd:
                            ben_msg += f"\n• *{bt}* — {bd}"
                        else:
                            ben_msg += f"\n• {bt}"
                    dispatcher.utter_message(text=ben_msg)

                # ---- Message 7: Ideal For (if available) ----
                if ideal_for:
                    ideal_msg = " *Ideal For:*\n"
                    for item in ideal_for:
                        ideal_msg += f"\n• {item}"
                    dispatcher.utter_message(text=ideal_msg)

                # ---- Message 8: Extra Info - Use Cases, Add-ons (if available) ----
                if extra_info:
                    # Group by section
                    sections = {}
                    for ei in extra_info:
                        sec = ei.get('section', 'Other') if isinstance(ei, dict) else 'Other'
                        if sec not in sections:
                            sections[sec] = []
                        et = ei.get('title', '') if isinstance(ei, dict) else str(ei)
                        ed = ei.get('description', '') if isinstance(ei, dict) else ''
                        sections[sec].append({"title": et, "description": ed})

                    for sec_name, items in sections.items():
                        # For Digital Corporate Banking, skip generic EBS summary paragraphs.
                        if user_intent == "Digital Corporate Banking" and sec_name == "Summary":
                            continue

                        if sec_name == "Summary":
                            for item in items:
                                dispatcher.utter_message(text=f"📋 {item.get('description', '')}")
                        else:
                            extra_msg = f" *{sec_name}:*\n"
                            for item in items[:6]:
                                et = item.get('title', '')
                                ed = item.get('description', '')
                                if ed:
                                    extra_msg += f"\n• *{et}* — {ed[:100]}"
                                else:
                                    extra_msg += f"\n• {et}"
                            dispatcher.utter_message(text=extra_msg)

                # ---- Navigation buttons ----
                nav_buttons = [
                    {"title": "⬅ Back to Products", "payload": "/Products"},
                    {"title": " Home", "payload": "/Home"}
                ]
                dispatcher.utter_message(text="Explore more:", buttons=nav_buttons)

            else:
                dispatcher.utter_message(text=f"Sorry, I couldn't find details for {user_intent}.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons=[{"title": "Back to Products", "payload": "/Products"}, {"title": "Home", "payload": "/Home"}]
                )

            # Log to MySQL
            conn = None
            try:
                conn = get_db_connection()
                if conn and conn.is_connected():
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at) VALUES (%s, %s, %s, %s, NOW())",
                        (session_id, user_query, user_intent, response_text[:500] if response_text else "")
                    )
                    conn.commit()
            except Error as e:
                print(f"MySQL log error: {e}")
            finally:
                if conn and conn.is_connected():
                    cur.close()
                    conn.close()

        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchServicesResponse(Action):
    def name(self):
        return "Services_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                dispatcher.utter_message(text="*Our Services*")
                dispatcher.utter_message(text="We provide end-to-end technology services tailored for public sector, enterprises, and development partners.")

                suggestions = json.loads(suggestions_json) if suggestions_json else []
                suggestions = [s for s in suggestions if s and s != "Home"]

                if suggestions:
                    services_summary = "\n".join([f"{idx}. {name}" for idx, name in enumerate(suggestions, 1)])
                    dispatcher.utter_message(text=f"Available services:\n\n{services_summary}")

                    service_buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    service_buttons.append({"title": "Home", "payload": "/Home"})
                    dispatcher.utter_message(text="Select a service to explore:", buttons=service_buttons)
                else:
                    dispatcher.utter_message(
                        text="No service options are available right now.",
                        buttons=[{"title": "Home", "payload": "/Home"}]
                    )
            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   
            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()
            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():


                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []

class FetchServicesDetailsResponse(Action):
    def name(self):
        return "Services_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text = ""  # Initialize the response text

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            # Fetch the response and suggestions from the 'nlu_training_data' table
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result

                formatted_text = _format_service_content(response_text)
                chunks = _chunk_text(formatted_text, max_chars=900)
                response_text_short = chunks[0] if chunks else formatted_text
                response_text_remaining = "\n\n".join(chunks[1:]) if len(chunks) > 1 else None

                dispatcher.utter_message(text=f"*{user_intent}*\n\n{response_text_short}")

                # -----------------------------Back To Services------------------------
                Services_Back_home_buttons = [{"title": "Back", "payload": "/Services"},{"title": "Home", "payload": "/Home"}]
                see_more_button= [{"title": "See More", "payload": "/see_more_example"}]
                # -----------------------------Back To Services------------------------
                
                # Check if there's additional text to show
                if response_text_remaining:
                    see_more_button.extend(Services_Back_home_buttons)
                    dispatcher.utter_message(text="Need more information? Click below!", buttons=see_more_button)

                    # Store the remaining response in a slot for retrieval in a new action
                    return [SlotSet("remaining_example", response_text_remaining),SlotSet("back_button", 'Services')]
                else:
                    # Only Back and Home buttons if no remaining text
                    dispatcher.utter_message(text="Need to go back or start something new?", buttons=Services_Back_home_buttons)

            # # Insert into the chatbot_session_info table
            # insert_query = """
            # INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
            # VALUES (?, ?, ?, ?, datetime('now'))
            # """
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))
            # connection.commit()

            conn = None  # Initialize connection to None
            try:
                # Connect to the database using the configuration dictionary
                conn = get_db_connection()

                if conn and conn.is_connected():


                    # Create a cursor object
                    cursor = conn.cursor()

                    # SQL query to insert data
                    insert_query = """
                    INSERT INTO chatbot_session_info (session_id, user_query, query_intent, query_response, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    """

                    # Execute the query
                    cursor.execute(insert_query, (session_id, user_query, user_intent, response_text))

                    # Commit the transaction
                    conn.commit()


            except Error as e:
                print(f"Error while connecting to MySQL: {e}")

            finally:
                # Close the cursor and connection
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()


        except sqlite3.Error as err:
            dispatcher.utter_message(text=f"Error: {err}")
        finally:
            if connection:
                cursor.close()
                connection.close()

        return []
    
# Action to handle 'see_more' and show remaining buttons
class ActionShowRemainingExample(Action):
    def name(self):
        return "action_show_remaining_example"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        # Retrieve remaining buttons from slot
        remaining_example = tracker.get_slot("remaining_example")
        back_button = tracker.get_slot("back_button")

        if back_button:
            back_home_buttons = [{"title":"Back", "payload":f"/{back_button}"},{"title":"Home", "payload":"/Home"}]
        else:
            back_home_buttons = [{"title":"Home", "payload":"/Home"}]

        if remaining_example:
            # For partnership flow, show all remaining content in a single follow-up.
            if back_button == "Partnership_and_Collaboration":
                dispatcher.utter_message(text=_format_service_content(remaining_example))
                dispatcher.utter_message(text="Need to go back or start something new?", buttons=back_home_buttons)
                return [SlotSet("remaining_example", None)]

            chunks = _chunk_text(_format_service_content(remaining_example), max_chars=900)
            if chunks:
                dispatcher.utter_message(text=chunks[0])

            if len(chunks) > 1:
                next_remaining = "\n\n".join(chunks[1:])
                more_buttons = [{"title": "See More", "payload": "/see_more_example"}]
                more_buttons.extend(back_home_buttons)
                dispatcher.utter_message(text="Explore more details:", buttons=more_buttons)
                return [SlotSet("remaining_example", next_remaining)]

            dispatcher.utter_message(text="Need to go back or start something new?", buttons=back_home_buttons)
            return [SlotSet("remaining_example", None)]
        else:
            dispatcher.utter_message(text="There are no more options available.")
            return []
        

# Action to handle 'see_more' and show remaining buttons
class ActionShowRemainingButtons(Action):
    def name(self):
        return "action_show_remaining_buttons"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        # Retrieve remaining buttons from slot
        remaining_buttons = tracker.get_slot("remaining_buttons")
        back_button = tracker.get_slot("back_button")
        if back_button:
            back_home_buttons = [{"title":"Back", "payload":f"/{back_button}"},{"title":"Home", "payload":"/Home"}]
        else:
            back_home_buttons = [{"title":"Home", "payload":"/Home"}]

        if not remaining_buttons:
            dispatcher.utter_message(text="There are no more options available.")
            return []

        remaining_buttons = remaining_buttons.split(',')
        buttons = [{"title": button, "payload": f"/{button}"} for button in remaining_buttons]
        buttons.extend(back_home_buttons)

        if remaining_buttons:
            dispatcher.utter_message(text=f"Here are more options for you", buttons=buttons)
            return []
        else:
            dispatcher.utter_message(text="There are no more options available.")
            return []
        

# Additional action to handle "see more"
class ShowRemainingText(Action):
    def name(self):
        return "action_show_remaining_text"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        # Retrieve remaining text from slot
        remaining_text = tracker.get_slot("response_text_remaining")
        if remaining_text:
            dispatcher.utter_message(text=remaining_text)
            # Only Back and Home buttons if no remaining text
            dispatcher.utter_message(
                text="Need to go back or start something new?",
                buttons=[
                    {"title": "Back", "payload": "/Services"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )
        else:
            dispatcher.utter_message(text="There's no more information to show.")
            # Only Back and Home buttons if no remaining text
            dispatcher.utter_message(
                text="Need to go back or start something new?",
                buttons=[
                    {"title": "Back", "payload": "/Services"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )

        # Clear the slot after displaying
        return [SlotSet("response_text_remaining", None)]