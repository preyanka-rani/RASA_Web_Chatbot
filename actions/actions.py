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

class ActionFetchInitialSuggestions(Action):
    def name(self):
        return "action_fetch_initial_suggestions"

    def run(self, dispatcher: CollectingDispatcher, tracker, domain):
        # Initial suggestions for new users
        # initial_suggestions = ["Career","Contact Us","About Us", "Products", "Solution Types"] 
        initial_suggestions = ["Career","Contact Us","About Us"] 

        # Create buttons for initial suggestions
        buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in initial_suggestions]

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
                # Split response_text into first 150 characters and the remaining
                if len(response_text)>200:
                    response_text_short = response_text[:150]
                    response_text_remaining = response_text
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

            # Fetch the response and suggestions from the 'nlu_training_data' table based on Subscribe Job Announcement
            query = "SELECT intent, text FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, ("Subscribe Job Announcement",))
            Subscribe_result = cursor.fetchone()

            if result:
                #Get response text and suggestions from result
                response_text, suggestions_json = result
                response_text = json.loads(response_text)  
                if response_text[0] != 'NAN':
                    for text in response_text:                       
                        # Parse HTML response
                        soup = BeautifulSoup(text, "html.parser")
                        #Get only text
                        clean_text = soup.get_text()

                        # If there are links, turn them into Hyperlinks
                        links = soup.find_all("a")
                        hyperlinks = []
                        for idx, link in enumerate(links):
                            job_title = link.get_text()  # Get the job title text
                            job_url = link['href']  # Get the URL
                            hyperlink = f"[View Details]({job_url})\n"  # Markdown format for clickable links
                            hyperlinks.append(hyperlink)

                        # Combine all hyperlinks in the response text
                        hyperlink_response = "\n".join(hyperlinks)
                        if len(clean_text)>150:
                            # Send the only text of response text
                            dispatcher.utter_message(text=f"# {clean_text[:130]} ...")
                        else:
                            # Send the only text of response text
                            dispatcher.utter_message(text=f"# {clean_text} ...")
                        # Send the hyperlinks of response text
                        dispatcher.utter_message(text=f"{hyperlink_response}")
                else:
                    if user_intent == 'internship':
                        dispatcher.utter_message(text="Currently, we don't have any internship opportunities available.")
                    elif user_intent =='job_circular':
                        dispatcher.utter_message(text="Currently, We don't have any job opportunities available.")

            if Subscribe_result:
                #Get response text and intent from Subscribe_result
                intent, response_text = Subscribe_result

                # Parse HTML response
                soup = BeautifulSoup(response_text, "html.parser")
                #Get only text
                clean_text = soup.get_text()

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

                # -----------------------------Back To The Career Suggestions------------------------
                Career_buttons = [{"title": "Back", "payload": "/Career"}]
                # -----------------------------Back To The Career Suggestions------------------------
                
                # Send suggestions if available
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  
                    buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    Career_buttons.extend(buttons)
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
    

class FetchContactUsDhakaOfficeResponse(Action):
    def name(self):
        return "Dhaka_Office_response"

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
                # -----------------------------Back To The Career Suggestions------------------------
                Contact_back_buttons = [{"title": "Back", "payload": "/Contact Us"},{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The Career Suggestions------------------------
                # Send suggestions if available
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  # Convert back to list
                    buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    buttons.extend(Contact_back_buttons)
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
                # -----------------------------Back To The Career Suggestions------------------------
                if user_intent in ['Corporate Office, karwan Bazar','Rajshahi Office','Hi-Tech City, kaliakair,Gazipur']:
                   Contact_back_buttons = [{"title": "Back", "payload": "/Contact Us"}]
                else:
                    Contact_back_buttons = [{"title": "Back", "payload": "/Dhaka Office"}]
                
                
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
                dispatcher.utter_message(text=f"We deliver different type of products like {response_text}")
                # -----------------------------Back To The Clients------------------------
                Product_home_buttons = [{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The Clients------------------------
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)  # Convert back to list
                    buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions]
                    buttons.extend(Product_home_buttons)
                    dispatcher.utter_message(text="Discover more about our products or start something new?", buttons=buttons)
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
    
class FetchProductsDetailsResponse(Action):
    def name(self):
        return "Products_details_response"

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
                # dispatcher.utter_message(text=f"{response_text}")
                # -----------------------------Back To The Products------------------------
                Product_Back_home_buttons = [{"title": "Back", "payload": "/Products"},{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The Products------------------------
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)
                    initial_buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions[:5]]
                    
                    # Additional "See More" button if there are more than 5 suggestions
                    if len(suggestions) > 5:
                        see_more_button = [{"title": "See More", "payload": "/see_more_buttons"}]
                        initial_buttons.extend(see_more_button)
                    
                    initial_buttons.extend(Product_Back_home_buttons)
                    dispatcher.utter_message(text=f"Discover more about {user_intent}", buttons=initial_buttons)
                
                # Store additional buttons in a slot if necessary
                if len(suggestions) > 5:
                    remaining_buttons = [suggestion for suggestion in suggestions[5:]]
                    # remaining_buttons.extend(Solutions_Back_home_buttons)
                    remaining_buttons = ','.join(remaining_buttons)
                    return [SlotSet("remaining_buttons", remaining_buttons),SlotSet("back_button", 'Products')]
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

class FetchSolutionsTypeResponse(Action):
    def name(self):
        return "Solutions_type_response"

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
                dispatcher.utter_message(text=f"We deliver different type of solutions like {response_text}")
                # -----------------------------Back To The Products------------------------
                home_buttons = [{"title": "Home", "payload": "/Home"}]
                # -----------------------------Back To The Products------------------------
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)
                    initial_buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions[:5]]
                    
                    # Additional "See More" button if there are more than 5 suggestions
                    if len(suggestions) > 5:
                        see_more_button = [{"title": "See More", "payload": "/see_more_buttons"}]
                        initial_buttons.extend(see_more_button)
                    
                    initial_buttons.extend(home_buttons)
                    dispatcher.utter_message(text=f"Discover more about {user_intent}", buttons=initial_buttons)
                
                # Store additional buttons in a slot if necessary
                if len(suggestions) > 5:
                    remaining_buttons = [suggestion for suggestion in suggestions[5:]]
                    # remaining_buttons.extend(Solutions_Back_home_buttons)
                    remaining_buttons = ','.join(remaining_buttons)
                    return [SlotSet("remaining_buttons", remaining_buttons),SlotSet("back_button", None)]   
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

class FetchSolutionsTypeDetailsResponse(Action):
    def name(self):
        return "Solutions_type_details_response"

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
                dispatcher.utter_message(text=f"{response_text_short}")

                # -----------------------------Back To The Solution Types------------------------
                Product_Back_home_buttons = [{"title": "Back", "payload": "/Solution Types"},{"title": "Home", "payload": "/Home"}]
                see_more_button= [{"title": "See More", "payload": "/see_more_example"}]
                # -----------------------------Back To The Solution Types------------------------
                
                # Check if there's additional text to show
                if response_text_remaining:
                    see_more_button.extend(Product_Back_home_buttons)
                    dispatcher.utter_message(text="Need more information? Click below!", buttons=see_more_button)

                    # Store the remaining response in a slot for retrieval in a new action
                    return [SlotSet("remaining_example", response_text_remaining),SlotSet("back_button", 'Solution Types')]
                else:
                    # Only Back and Home buttons if no remaining text
                    dispatcher.utter_message(text="Need to go back or start something new?", buttons=Product_Back_home_buttons)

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
    
class FetchSolutionsResponse(Action):
    def name(self):
        return "Solutions_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')
        session_id = tracker.sender_id
        connection = None
        response_text = ""

        try:
            # Connect to the SQLite database
            connection = sqlite3.connect('ba.db')
            cursor = connection.cursor()
            query = "SELECT text, suggestions FROM nlu_training_data WHERE intent = ?"
            cursor.execute(query, (user_intent,))
            result = cursor.fetchone()

            if result:
                response_text, suggestions_json = result
                dispatcher.utter_message(text="We offer the customer-oriented innovative IT solutions and services allowing clients to embrace the technologies that stimulate their companies’ future growth.")
                
                Solutions_Back_home_buttons = [
                    {"title": "Back", "payload": "/Solution Types"},
                    {"title": "Home", "payload": "/Home"}
                ]

                # Load and limit suggestions to 5 buttons initially
                if suggestions_json:
                    suggestions = json.loads(suggestions_json)
                    initial_buttons = [{"title": suggestion, "payload": f"/{suggestion}"} for suggestion in suggestions[:5]]
                    
                    # Additional "See More" button if there are more than 5 suggestions
                    if len(suggestions) > 5:
                        see_more_button = [{"title": "See More", "payload": "/see_more_buttons"}]
                        initial_buttons.extend(see_more_button)
                    
                    initial_buttons.extend(Solutions_Back_home_buttons)
                    dispatcher.utter_message(text=f"Discover more about {user_intent}", buttons=initial_buttons)
                
                # Store additional buttons in a slot if necessary
                if len(suggestions) > 5:
                    remaining_buttons = [suggestion for suggestion in suggestions[5:]]
                    # remaining_buttons.extend(Solutions_Back_home_buttons)
                    remaining_buttons = ','.join(remaining_buttons)
                    return [SlotSet("remaining_buttons", remaining_buttons),SlotSet("back_button", 'Solution Types')]

            else:
                dispatcher.utter_message(text="Sorry, I don't know how to respond to that.")
                dispatcher.utter_message(
                    text="Start something new?",
                    buttons = [{"title": 'Home', "payload": f"/Home"}]
                )   

            # # Insert the session info into the database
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
            dispatcher.utter_message(text=f"Here are more example for you \n\n{remaining_example}")
            dispatcher.utter_message(text=f"Need to go back or start something new?", buttons=back_home_buttons)
            return []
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
        remaining_buttons = remaining_buttons.split(',')
        buttons = [{"title": button, "payload": f"/{button}"} for button in remaining_buttons]
        buttons.extend(back_home_buttons)

        if remaining_buttons:
            dispatcher.utter_message(text=f"Here are more options for you", buttons=buttons)
            return []
        else:
            dispatcher.utter_message(text="There are no more options available.")
            return []
        

class FetchSolutionsDetailsResponse(Action):
    def name(self):
        return "Solutions_details_response"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain):
        user_intent = tracker.get_intent_of_latest_message()
        user_query = tracker.latest_message.get('text')  # Get the latest user query
        session_id = tracker.sender_id  # This will act as the user session ID
        connection = None  # Initialize connection to None
        response_text_short = ""  # Initialize the short response text
        response_text_remaining = ""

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
                # Split response_text into first 150 characters and the remaining
                if len(response_text)>200:
                    response_text_short = response_text[:150]
                    response_text_remaining = response_text
                else:
                    response_text_short = response_text
                    response_text_remaining = None

                dispatcher.utter_message(text=f"{response_text_short}...")
                
                # Check if there's additional text to show
                if response_text_remaining:
                    dispatcher.utter_message(
                        text="Need more information? Click below!",
                        buttons=[
                            {"title": "See More", "payload": "/see_more"},
                            {"title": "Back", "payload": "/Solutions"},
                            {"title": "Home", "payload": "/Home"}
                        ]
                    )
                    # Store the remaining response in a slot for retrieval in a new action
                    return [SlotSet("response_text_remaining", response_text_remaining)]
                else:
                    # Only Back and Home buttons if no remaining text
                    dispatcher.utter_message(
                        text="Need to go back or start something new?",
                        buttons=[
                            {"title": "Back", "payload": "/Solutions"},
                            {"title": "Home", "payload": "/Home"}
                        ]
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
            # cursor.execute(insert_query, (session_id, user_query, user_intent, response_text_short))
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
                    {"title": "Back", "payload": "/Solutions"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )
        else:
            dispatcher.utter_message(text="There's no more information to show.")
            # Only Back and Home buttons if no remaining text
            dispatcher.utter_message(
                text="Need to go back or start something new?",
                buttons=[
                    {"title": "Back", "payload": "/Solutions"},
                    {"title": "Home", "payload": "/Home"}
                ]
            )

        # Clear the slot after displaying
        return [SlotSet("response_text_remaining", None)]