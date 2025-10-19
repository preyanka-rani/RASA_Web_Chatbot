import sqlite3
from collections import defaultdict
import json
import yaml
import re
import time
from datetime import datetime
import requests
from tenacity import retry, wait_fixed, stop_after_attempt

DB_CONFIG = 'ba.db'

# Token storage and configuration
client_id = "ba-chat-bot-client"
client_secret = "vt3caOefZCjYtFgLTWGLZAgVLiXWCW37"
auth_url = "https://idpv2.oss.net.bd/realms/INSIGHTDB-V2-PROD/protocol/openid-connect/token"
access_token = None
token_expiry = None  # Timestamp to check if token is expired

# Function to request a new access token
def get_access_token():
    global access_token, token_expiry
    response = requests.post(auth_url, data={
        'grant_type': 'client_credentials',
        'client_id': client_id,
        'client_secret': client_secret
    })
    if response.status_code == 200:
        token_data = response.json()
        access_token = token_data['access_token']
        expires_in = token_data.get('expires_in', 3600)  # Default to 1 hour if not provided
        token_expiry = time.time() + expires_in  # Calculate expiry time
        return access_token
    else:
        raise Exception("Failed to obtain access token")

@retry(wait=wait_fixed(2), stop=stop_after_attempt(10))
def api_request(api_url,params=None):
    global access_token

    # Check if the access token is expired or not obtained yet
    if not access_token or time.time() >= token_expiry:
        access_token = get_access_token()  # Refresh token if expired
    # Make the API request with the valid access token
    headers = {'Authorization': f'Bearer {access_token}'}
    response = requests.get(api_url, headers=headers,params=params)
    return response




# Function to fetch training data
def fetch_training_data():
    # connection = mysql.connector.connect(**DB_CONFIG)
    connection = sqlite3.connect(DB_CONFIG)
    cursor = connection.cursor()
    cursor.execute("SELECT intent, text FROM nlu_training_data")
    training_data = cursor.fetchall()
    cursor.close()
    connection.close()
    return training_data

# Generate NLU file
def generate_nlu():
    data = fetch_training_data()

    with open('data/nlu.yml', 'w') as file:

        file.write("version: '3.1.0'\n")
        file.write("nlu:\n")
        file.write(f"- intent: Home\n")
        file.write(f"  examples: |\n")
        file.write(f"    - Home\n")

        file.write(f"- intent: see_more\n")
        file.write(f"  examples: |\n")
        file.write(f"    - see_more\n")

        file.write(f"- intent: see_more_products_des\n")
        file.write(f"  examples: |\n")
        file.write(f"    - see_more_products_des\n")

        file.write(f"- intent: see_more_buttons\n")
        file.write(f"  examples: |\n")
        file.write(f"    - see_more_buttons\n")

        file.write(f"- intent: see_more_example\n")
        file.write(f"  examples: |\n")
        file.write(f"    - see_more_example\n")

        file.write(f"- intent: Dhaka Office\n")
        file.write(f"  examples: |\n")
        file.write(f"    - Dhaka Office\n")

        
        for row in data:
        # Assuming intent is in the first column (index 0)
            intent = row[0]  # Access the first element of the tuple
            file.write(f"- intent: {intent}\n")
            file.write(f"  examples: |\n")
            file.write(f"    - {intent}\n")
    
# Generate stories file
def generate_stories():
    data = fetch_training_data()
    # os.makedirs('data', exist_ok=True)
    connection = sqlite3.connect(DB_CONFIG)
    cursor = connection.cursor()
    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Contact Us",))
    contact_list = cursor.fetchone()
    cursor.execute(query, ("Dhaka Office",))
    dhaka_contact_list = cursor.fetchone()
    dhaka_contact_list = list(dhaka_contact_list)
    dhaka_contact_list = dhaka_contact_list[0].split('\n\n')
    contact_list = list(contact_list)
    contact_list = contact_list[0].split('\n\n')
    contact_list.extend(dhaka_contact_list)

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("About Us",))
    Abouts_list = cursor.fetchone()
    Abouts_list = list(Abouts_list)
    Abouts_list = Abouts_list[0].split('\n\n')

    # print("-----------------------------",Abouts_list)

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Products",))
    Product_list = cursor.fetchone()
    Product_list = list( Product_list)
    Product_list =  Product_list[0].split('\n')

    # print("-----------------------------", Product_list)

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Clients",))
    clients_list = cursor.fetchone()
    clients_list = list(clients_list)
    clients_list = clients_list[0].split('\n\n')
    # print("clients----------------------",clients_list)

    query = "SELECT text,suggestions FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Solution Types",))
    solutions_type_list = cursor.fetchone()
    text, solutions_type_list = solutions_type_list
    solutions_type_list = json.loads(solutions_type_list) 

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Solutions",))
    solutions_list = cursor.fetchone()
    solutions_list = list(solutions_list)
    solutions_list = solutions_list[0].split('\n\n')
    # print("clients----------------------",clients_list)

    cursor.close()
    connection.close()
    with open('data/stories.yml', 'w') as file:
        # os.chmod('data/nlu.yml', 0o666)
        file.write("version: '3.1.0'\n")
        file.write("stories:\n")

        # Initial story for fetching initial suggestions
        file.write("- story: Home_suggestions_story\n")
        file.write("  steps:\n")
        file.write("  - intent: Home\n")
        file.write("  - action: action_fetch_initial_suggestions\n\n")
        # Initial story for fetching initial suggestions
        file.write("- story: initial_suggestions_story\n")
        file.write("  steps:\n")
        file.write("  - intent: initial\n")
        file.write("  - action: action_fetch_initial_suggestions\n\n")

        # Initial story for fetching see more info
        file.write("- story: see_more_products_des_story\n")
        file.write("  steps:\n")
        file.write("  - intent: see_more_products_des\n")
        file.write("  - action: action_show_products_des_remaining_text\n\n")
    
        file.write("- story: see_more_story\n")
        file.write("  steps:\n")
        file.write("  - intent: see_more\n")
        file.write("  - action: action_show_remaining_text\n\n")

        file.write("- story: see_more_buttons_story\n")
        file.write("  steps:\n")
        file.write("  - intent: see_more_buttons\n")
        file.write("  - action: action_show_remaining_buttons\n\n")

        file.write("- story: see_more_example_story\n")
        file.write("  steps:\n")
        file.write("  - intent: see_more_example\n")
        file.write("  - action: action_show_remaining_example\n\n")
        for row in data:
            intent = row[0] 
            if intent == 'Career':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Career_response\n")
            elif intent == 'job_circular' or intent == 'internship':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Circular_response\n")
            elif intent == 'Contact Us':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: contact_us_response\n")
            elif intent == 'Dhaka Office':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Dhaka_Office_response\n")
            elif intent in contact_list:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: contact_details_response\n")
            elif intent == 'About Us':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: about_us_response\n")
            elif intent in Abouts_list and intent != 'Clients':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: about_us_details_response\n")
            elif intent == 'Clients':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Clients_response\n")
            elif intent in clients_list:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Clients_details_response\n")
            elif intent == 'Products':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Products_response\n")
            elif intent in Product_list:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Products_details_response\n")
            elif intent == 'Solution Types':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Solutions_type_response\n")
            elif intent in solutions_type_list and intent != 'Solutions':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Solutions_type_details_response\n")
            elif intent == 'Solutions':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Solutions_response\n")           
            elif intent in solutions_list:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Solutions_details_response\n")
            else:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: action_fetch_response\n")
# Function to remove HTML tags, handling non-string values
def remove_html_tags(text):
    if isinstance(text, str):
        text = re.sub(r'<.*?>', '', text)
        # Remove leading/trailing and excessive whitespace, newlines, and carriage returns
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    return text  # Return the original value if it's not a string
    


def data_insert_from_api():
    # API endpoint
    ba_resources_info_url = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_resources_info"
    ba_industry_info_url = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_industry_info"
    ba_client_info = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_client_info"
    Job_Circular = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba-job-circular"
    Office_name = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba-offices"
    ba_contact = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_contacts"
    product_info = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba-product-info-v2"
    solution_info = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_solution_by_category"
    solutions_details = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/ba_solution_info_details"
    crm_data_acquisitions = "https://data.ba-systems.com/api/api-bank/data-hub/ba-chat-bot-client/crm_data_acquisitions"

    ba_resources_info_url_response = api_request(ba_resources_info_url)
    response_ba_industry_info = api_request(ba_industry_info_url) 
    ba_industry_info_url_response = api_request(ba_industry_info_url)
    Job_Circular_response = api_request(Job_Circular)
    ba_contact_response = api_request(ba_contact)
    product_info_response = api_request(product_info)
    crm_data_acquisitions_response = api_request(crm_data_acquisitions)
    solution_info_response = api_request(solution_info, params={'category_name': "Solution"})
    solutions_details_response = api_request(solutions_details)

    # Collect all responses
    responses = [
        ba_resources_info_url_response,
        response_ba_industry_info,
        ba_industry_info_url_response,
        Job_Circular_response,
        ba_contact_response,
        product_info_response,
        crm_data_acquisitions_response,
        solution_info_response,
        solutions_details_response
    ]

    def check_status_param_api():
        status_codes = []
        data = ba_industry_info_url_response.json()
        if 'data' in data:
            for item in data['data']:
                # Ensure 'id' exists in each item
                if 'id' in item:
                    params = {
                        'industry_id': item['id']
                    }
                    time.sleep(1)
                    ba_client_info_response = api_request(ba_client_info, params=params)
                    # Store the status code of the subsequent API request
                    status_codes.append(ba_client_info_response.status_code)
                else:
                    print("Missing 'id' in one of the items in 'data'.")
                    status_codes.append(None)  # Add None for missing 'id'
        else:
            print("Key 'data' is missing in the response JSON.")
            status_codes.append(None)  # Add None for missing 'data'
        return all(code == 200 for code in status_codes if code is not None)

    def check_status_code(response_list):
        #"""Check if all responses have a status code of 200."""
        return all(response.status_code == 200 for response in response_list)

    # Check if all responses have status code 200
    if check_status_code(responses) and check_status_param_api():
        print("All responses are 200.")

        db = sqlite3.connect(DB_CONFIG)
        cursor = db.cursor()
        try:
            # First, delete all data from the table
            delete_query = "DELETE FROM nlu_training_data"
            cursor.execute(delete_query)
            # Reset the auto-increment ID counter
            reset_query = "UPDATE SQLITE_SEQUENCE SET seq = 0 WHERE name = 'nlu_training_data'"
            cursor.execute(reset_query)
            # Commit the changes
            db.commit()
        except sqlite3.Error as e:
            print(f"An error occurred: {e}")
            db.rollback()

        End_Suggenstions_raw = ["Career","Contact Us","About Us", "Products", "Solution Types"]
        End_Suggenstions = json.dumps(End_Suggenstions_raw)

        #-----------------------------ba_resources_info------------------------------------------------
        # Process the API response (e.g., JSON)
        data = ba_resources_info_url_response.json()
        category_grouped = defaultdict(list)
        abouts_us = {
            "abouts us":['Clients']
        }
        for item in data['data']:
            category_grouped[item['category']].append(item['title'])
            if item['category'] not in abouts_us["abouts us"]:
                abouts_us["abouts us"].append(item['category'])
        

        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        abouts_us_suggesions= json.dumps(abouts_us["abouts us"])
        # Join office names as a string for insertion
        abouts_us_str = '\n\n'.join(abouts_us["abouts us"])

        # Step 3: Execute the insert query
        cursor.execute(insert_query, ("About Us",abouts_us_str,abouts_us_suggesions))
        db.commit()
        # Step 2: Check if category exists, if not, insert the data
        for category, titles in category_grouped.items():
            # Join the titles into a single string, separated by commas or any delimiter you prefer
            titles_list = list({val for val in titles if val != ''})
            titles_combined = '\n\n'.join(titles_list)
        
            #     # Insert query
            insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?, ?)"
            cursor.execute(insert_query, (category, titles_combined, End_Suggenstions))
        # Commit changes to the database
        db.commit()

        #-----------------------------ba_resources_info------------------------------------------------

        #-----------------------------ba_industry_info------------------------------------------------
        # Process the API response (e.g., JSON)
        data = response_ba_industry_info.json()
        client_data = {'Clients':[]}
        for item in data['data']: 
            if item['name'] and item['name']+" Clients" not in client_data['Clients']:  # If 'Clients' is not None and not already in the Clients list
                client_data['Clients'].append(item['name']+" Clients")

        for clients_intent, clients_value in client_data.items():
            Clients_suggesions= json.dumps(client_data['Clients'])
            clients_values = "\n\n".join(clients_value)
        

            query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
            cursor.execute(query, (clients_intent, clients_values,Clients_suggesions))
        # Commit changes to the database
        db.commit()

    #     #-----------------------------ba_industry_info------------------------------------------------


    #     #-------------------------------------ba_client_info-------------------------------------------

        Clients_Suggenstions = ['Home']
        Clients_Suggenstions = json.dumps(Clients_Suggenstions)
        # Process the API response (e.g., JSON)
        data = ba_industry_info_url_response.json() 
        unique_names = []
        id_name_dict = {}

    # Iterate over the data to store only unique names
        for item in data['data']:
            if item['name'] is not None and item['name'] not in unique_names:
                unique_names.append(item['name'])  
                id_name_dict[item['id']] = item['name']

        industry_title_dict = {}

        for industry_id, industry_name in id_name_dict.items():
            # Define the parameters for the request using the current industry_id
            params = {
                'industry_id': industry_id
            }
            ba_client_info_response = api_request(ba_client_info, params=params)
            data2 = ba_client_info_response.json()
            # Extract the titles and store them in a list for the current industry_name
            titles = [record['title'] for record in data2['data']]
            
            # Store the industry_name as key and the list of titles as value
            industry_title_dict[industry_name] = titles
            
        # Loop through the industry_title_dict to insert data
        for industry_name, titles in industry_title_dict.items():
            # Combine the list of titles into a single string (separated by double new line)
            combined_titles = '\n\n'.join(titles)
        
            # SQL query to insert data into the nlu_training_data table
            insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?,?)"
            # Insert the intent (industry_name) and text (combined titles)
            industry_name =  industry_name + " Clients"
            cursor.execute(insert_query, (industry_name, combined_titles,Clients_Suggenstions))

        # Commit the transaction
        db.commit()
    # #-------------------------------------ba_client_info-------------------------------------------


    #--------------------------------------Job Circular--------------------------------------------
        Job_Suggenstions = ['Home']
        Job_Suggenstions = json.dumps(Job_Suggenstions)
        # Make sure this returns JSON
        data = Job_Circular_response.json()       
        #Group job titles and URLs by 'circular_type'
        job_info_grouped = defaultdict(list)
        career_info = {
                        "career":[]
                        }
        carerr_list = []
        for job in data['data']:
            circular_type = job['circular_type']
            job_title = job['job_title']
            url = job['url']
            job_context = job['job_context']

            # Append the job title and URL as a combined string for each circular_type
            job_info_grouped[circular_type].append(f"<a href='{url}'>{job_title}</a>\n\n{job_context}")
            if circular_type not in carerr_list:
                carerr_list.append(circular_type)
                career_info["career"].append(circular_type)

        if 'job_circular' not in carerr_list and 'internship' in carerr_list:
            job_info_grouped["job_circular"].append('NAN')
            career_info["career"].append('job_circular')
        if 'internship' not in carerr_list and 'job_circular' in carerr_list:
            job_info_grouped["internship"].append('NAN')
            career_info["career"].append('internship')

        #Insert the Career data into the database
        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        career_suggesions= json.dumps(career_info["career"])
        # Join all circular type as a string for insertion
        Career_type_str = '\n\n'.join(career_info["career"])

        cursor.execute(insert_query, ("Career",Career_type_str, career_suggesions))
        db.commit()


        #Insert the Job list data with corresponding circular type into the database
        for circular_type, job_list in job_info_grouped.items():
            # Join all the job job_list and URLs into a single string, separated by a delimiter newlines
            job_list = json.dumps(job_list)
            
            insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
            cursor.execute(insert_query, (circular_type, job_list, Job_Suggenstions))

        # Commit the changes to the database
        db.commit()
    #--------------------------------------Job Circular--------------------------------------------


    #---------------------------------------Subscribe Job Announcement---------------------------------

        # Assuming your table has a column named 'office_names' to store the office names as text
        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        # Join office names as a string for insertion
        Subscribe_Job_Announcement = ''.join("<a href='https://ba-systems.com/career#baSubscribeModal'>Subscribe Job Announcement</a>")
        # Career_type_str = '\n'.join(f"{idx+1}. {career}" for idx, career in enumerate(career_info["career"]))

        # Step 3: Execute the insert query
        cursor.execute(insert_query, ("Subscribe Job Announcement",Subscribe_Job_Announcement, Job_Suggenstions))
        db.commit()
    #---------------------------------------Subscribe Job Announcement---------------------------------

    # #--------------------------------------office name --------------------------------------------

        data = ba_contact_response.json()  # Make sure this returns JSON

        #Extract all office names and store them in a dictionary under the key 'office_name'
        office_dict = {
            "Contact us": [office['office_name'].strip() for office in data['data'] if office['office_name'].strip() not in ['Anywhere in Bangladesh', 'Virtual','Mirpur-DOHS','Ashkona, Dakshinkhan','Bijoy nagor','Call Center, Uttara Dhaka, Bangladesh']]
        }
        dhaka_office = {
        "Dhaka Office": [office['office_name'].strip() for office in data['data'] if office['office_name'].strip() not in ['Anywhere in Bangladesh', 'Virtual','Corporate Office, karwan Bazar','Rajshahi Office','Hi-Tech City, kaliakair,Gazipur']]
        }
        #Insert the 'office_names' to store as text 
        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        # Join office names as a string for insertion
        dhaka_office_names_str = '\n\n'.join(dhaka_office["Dhaka Office"])
        #Add Home button to the Suggesions
        dhaka_office_suggesions= json.dumps(dhaka_office["Dhaka Office"])
        #Execute the insert query
        cursor.execute(insert_query, ("Dhaka Office", dhaka_office_names_str,  dhaka_office_suggesions))
        db.commit()

        #Insert the 'office_names' to store as text 
        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        # Join office names as a string for insertion
        office_names_str = '\n\n'.join(office_dict["Contact us"])
        #Add Home button to the Suggesions
        office_dict["Contact us"].extend(['Dhaka Office','Home'])
        Office_suggesions= json.dumps(office_dict["Contact us"])
        #Execute the insert query
        cursor.execute(insert_query, ("Contact Us", office_names_str,  Office_suggesions))
        db.commit()
    # #--------------------------------------office name --------------------------------------------

    # #-------------------------------------- Contact of office--------------------------------------
        Home_Suggenstions = ['Home']
        Home_Suggenstions = json.dumps(Home_Suggenstions)
        #Create a dictionary where office_name is key and contact details as value
        office_contact_dict = {
            entry["office_name"]: [
                f"Phone: {entry['phone_number']}",
                f"WhatsApp: {entry['whatsapp_number']}",
                f"Email: {entry['email']}",
                f"Address: {remove_html_tags(entry['address'])}"
            ]
            for entry in data['data']
        }

        #Insert office name and contact info as intent and text
        insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?, ?)"
        try:
            for office_name, contact_info in office_contact_dict.items():
                office_name = office_name.strip()
                contact_info = '\n\n'.join(contact_info)
                cursor.execute(insert_query, (office_name, contact_info, Home_Suggenstions))
            db.commit() 
        except Exception as e:
            print(f"An error occurred: {e}")
            db.rollback()  # Rollback in case of error
   # #-------------------------------------- Contact of office--------------------------------------

    # #-------------------------------------- Ba product info-------------------------------------------
        data = product_info_response.json()  # Make sure this returns JSON
        product_list = {
                "Products": []
            }
        Product_suggesions_list ={
            "Products features":[]
        }
        # Grouping data by 'category' with 'title' as values
        grouped_data = {}
        product_features_des = {}
        for item in data['data']:
            category = item['category']
            title = item['title']
            description = item['description']
            
            # Initialize the list if the category is not in the dictionary
            if category not in grouped_data:
                grouped_data[category] = []
                product_list['Products'].append(category)
                Product_suggesions_list['Products features'].append(category)
            # add crm info in products
            if category == "CRM":
                data_crm = crm_data_acquisitions_response.json()
                for crm in data_crm['data']:
                    title_crm = crm['title']
                    description_crm = crm['description']
                    if title_crm not in product_features_des:
                        product_features_des[title_crm] = description_crm
                    grouped_data[category].append(title_crm)
                    # Initialize the title and descripiton pair

            if title not in product_features_des : #and title != 'Customer relationship management'
                    product_features_des[title] = description

            
            # Append the title to the corresponding category
            grouped_data[category].append(title)

        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?, ?)"
        Product_suggesions= json.dumps(Product_suggesions_list['Products features'])
        # Join product category as a string for insertion
        product_names_str = '\n'.join(product_list['Products'])
    
        #Execute the insert query
        cursor.execute(insert_query, ("Products",product_names_str, Product_suggesions))
        db.commit()
        # Insert the grouped data into the database
        for category, titles in grouped_data.items():
            Product_features_suggesions= json.dumps(titles)
            # Join all the job titles and URLs into a single string, separated by a delimiter newlines)
            titles_text = "\n".join(titles)
            insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
            cursor.execute(insert_query, (category, titles_text,Product_features_suggesions))
        # Commit the changes to the database
        db.commit()
        # Assuming each title in `grouped_data` directly corresponds to a description in `product_features_des`
        for category, titles in grouped_data.items():
            # Zip titles and descriptions to pair them one-to-one
            for title in titles:
                description =product_features_des[title]
                # Convert Home Suggestions to JSON format
                Home_Suggestions = json.dumps([category, 'Home'])
                
                # Remove HTML tags from the description
                description_text = remove_html_tags(description)
                
                # Insert each title with corresponding description data into the database
                insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?, ?)"
                cursor.execute(insert_query, (title, description_text, Home_Suggestions))
                
        # Commit the changes to the database
        db.commit()
#-------------------------------------- Ba product info-------------------------------------------

#_____________________________________--Ba Soutions __________________________________________________


        # Process the API response (e.g., JSON)
        data = solution_info_response.json()  
        Solution_descrptions = {}
        Solutions_data = {}
        Solutions_data_suggesions_list = {}
        for item in data['data']:
            category = item['category']
            title = item['title']
            description = item['description']
            if category not in Solutions_data:
                Solutions_data[category] = []
                Solutions_data_suggesions_list[category]= []
                Solution_descrptions[title] = ""
            Solutions_data[category].append(title)
            Solutions_data_suggesions_list[category].append(title)
            Solution_descrptions[title] = description

        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?, ?)"
        Solutions_data_suggesions= json.dumps(Solutions_data_suggesions_list['Solution'])
        # Join product category as a string for insertion
        office_names_str = '\n\n'.join(Solutions_data['Solution'])
        #Execute the insert query
        cursor.execute(insert_query, ("Solutions",office_names_str,Solutions_data_suggesions))
        db.commit()

        # adding solutions back options
        End_Suggenstions_add_sln = ['Solutions']
        End_Suggenstions_add_sln.extend(End_Suggenstions_raw)
        End_Suggenstions_add_sln = json.dumps(End_Suggenstions_add_sln)
        # Insert the title with corresponding description data into the database
        for titles, description in Solution_descrptions.items():
            description = remove_html_tags(description)

            description_text = "".join(description)  

            insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?,?)"
            cursor.execute(insert_query, (titles, description_text,End_Suggenstions_add_sln))
        # Commit the changes to the database
        db.commit()

    # #_____________________________________--Ba Solutions __________________________________________________

    # #______________________________________ Ba Solutions details__________________________________________

        # Process the API response (e.g., JSON)
        data = solutions_details_response.json()  
        Solution_type_list = {}
        Solutions_type = {
            "Solution Types" : ['Solution']
        }
        Solution_type_suggesions_list = {
            "Solution Types" : ['Solutions']
        }
        Solutions_type_product = {}
        for item in data['data']:
            category = item['category']
            solutions = item['solutions'].split(',')
            products = item["products"].split(',')
            descriptions = item["description"].split('.')
            descriptions = '.'.join(descriptions[:-2])
            descriptions = descriptions+"."+"\n\nThere are some examples: "
            if category not in Solutions_type:
                Solution_type_list[category] = []
                Solutions_type_product[category] = []
                # Solutins_description[category] = ""
            Solutions_type["Solution Types"].append(category)
            Solution_type_suggesions_list["Solution Types"].append(category + " Solutions")
            Solution_type_suggesions_list["Solution Types"].append(category + " Products")
            Solution_type_list[category].append(descriptions)
            Solution_type_list[category].extend(solutions)  
            Solutions_type_product[category].append(descriptions)
            Solutions_type_product[category].extend(products)
            # Solutins_description[category] = descriptions

        insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
        Solution_type_suggesions= json.dumps(Solution_type_suggesions_list["Solution Types"])
        # Join product category as a string for insertion
        Solutions_type = ', '.join(Solutions_type["Solution Types"])
        #Execute the insert query
        cursor.execute(insert_query, ("Solution Types",Solutions_type, Solution_type_suggesions))
        db.commit()
        # Insert the title with corresponding description data into the database
        for category, solutions in Solution_type_list.items():
            # Join all the job titles and URLs into a single string, separated by a delimiter newlines
            solutions_list = "\n\n".join(solutions) 
            insert_query = "INSERT INTO nlu_training_data (intent, text,suggestions) VALUES (?, ?,?)"
            cursor.execute(insert_query, (category + " Solutions", solutions_list,End_Suggenstions))
        # Commit the changes to the database
        db.commit()

        # Insert the title with corresponding description data into the database
        for category, products in Solutions_type_product.items():
            # Join all the job titles and URLs into a single string, separated by a delimiter newlines 
            products_list = "\n\n".join(products) 
            insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?,?)"
            cursor.execute(insert_query, (category + " Products", products_list, End_Suggenstions))
        # Commit the changes to the database
        db.commit()

        #______________________________________ Ba Solutions details__________________________________________
        print("data upload successfully")
        cursor.close()
        db.close()
    else:
        print("Not all responses are 200.")



# Function to generate domain.yml file
def generate_domain():
    data = fetch_training_data()

    domain_data = {
        'version': '3.1.0',
        'intents': [],
        'actions': ['action_fetch_response','action_fetch_initial_suggestions','Career_response','Circular_response','contact_us_response','contact_details_response','about_us_response','about_us_details_response','Clients_response','Clients_details_response','Products_response','Products_details_response','Solutions_type_response','Solutions_type_details_response','Solutions_response','Solutions_details_response','action_show_remaining_text','action_show_products_des_remaining_text','action_show_remaining_buttons','action_show_remaining_example','Dhaka_Office_response'],
        'responses': {},
        'slots': {
            'response_text_remaining': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here',  # Set to None to retain the slot value as is
                        'intent': ['see_more','Solutions_details_response']  # Specify the intents that can trigger this slot
                    }
                ]
            },
            'user_products_slot': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here',  # Set to None to retain the slot value as is
                        'intent': ['see_more_products_des','action_fetch_response']  # Specify the intents that can trigger this slot
                    }
                ]
            },
            'remaining_buttons': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here', # Set to None to retain the slot value as is
                        'intent': ['see_more_buttons','Solutions_response']  # Specify the intents that can trigger this slot
                    }
                ]
            },
            'back_button': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here', # Set to None to retain the slot value as is
                        'intent': ['see_more_buttons','Solutions_response']  # Specify the intents that can trigger this slot
                    }
                ]
            },
            'remaining_example': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here', # Set to None to retain the slot value as is
                        'intent': ['see_more_example','Solutions_response']  # Specify the intents that can trigger this slot
                    }
                ]
            }

        },
        'session_config': {
            # 'initial_action': 'action_fetch_initial_suggestions',
            'session_expiration_time': 60,  # You can modify the time as needed
            'carry_over_slots_to_new_session': True,
              # Automatically send suggestions when a new session starts
        }
    }
    domain_data['intents'].extend(['Home','initial','see_more','see_more_products_des','see_more_buttons','see_more_example','Dhaka Office'])
    for row in data:
        intent = row[0]  # Assuming intent is in the first column (index 0)
        text = row[1]    # Assuming text is in the second column (index 1)

        # Add intent to the domain
        
        if intent not in domain_data['intents']:
            domain_data['intents'].append(intent)

    # Write the domain.yml file
    with open('domain.yml', 'w') as file:
        yaml.dump(domain_data, file, default_flow_style=False)

data_insert_from_api()
generate_domain()
generate_nlu()
generate_stories()