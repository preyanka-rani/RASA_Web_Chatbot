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

# New API Base URLs
BASE_URL = "https://backend.ba-systems.com"
EBS_BASE_URL = "https://ebs.ba-systems.com"

# Simple API request function for new Strapi CMS APIs
@retry(wait=wait_fixed(2), stop=stop_after_attempt(3))
def api_request(api_url, params=None):
   # "\"Make API request to Strapi CMS - no authentication needed for public endpoints\"\"
    try:
        response = requests.get(api_url, params=params, timeout=15)
        response.raise_for_status()
        return response
    except requests.exceptions.RequestException as e:
        print(f"API request failed: {e}")
        raise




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
    
    # Handle case where dhaka_contact_list might be None
    if dhaka_contact_list:
        dhaka_contact_list = list(dhaka_contact_list)
        dhaka_contact_list = dhaka_contact_list[0].split('\n\n')
    else:
        dhaka_contact_list = []
    
    contact_list = list(contact_list) if contact_list else []
    if contact_list:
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
    Product_list = list(Product_list)
    Product_list = Product_list[0].split('\n')

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Clients",))
    clients_list = cursor.fetchone()
    clients_list = list(clients_list)
    clients_list = clients_list[0].split('\n\n')

    query = "SELECT text FROM nlu_training_data WHERE intent = ?"
    cursor.execute(query, ("Services",))
    Services_list = cursor.fetchone()
    if Services_list:
        Services_list = list(Services_list)
        Services_list = Services_list[0].split('\n\n')
    else:
        Services_list = []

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
            elif intent == 'Services':
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Services_response\n")
            elif intent in Services_list:
                file.write(f"- story: {intent}_story\n")
                file.write("  steps:\n")
                file.write(f"  - intent: {intent}\n")
                file.write(f"  - action: Services_details_response\n")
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
    # New API endpoints from Strapi CMS
    about_us_url = f"{BASE_URL}/api/about-us?populate=deep"
    our_mission_url = f"{BASE_URL}/api/our-mission"
    customer_support_url = f"{BASE_URL}/api/customer-support-training"
    award_url = f"{BASE_URL}/api/award?populate=deep"
    
    # Services endpoints
    services_endpoints = {
        "AI-Driven Cybersecurity": f"{BASE_URL}/api/ai-driven-cybersecurity-service",
        "API Integration": f"{BASE_URL}/api/api-integration-solution",
        "Application Migration": f"{BASE_URL}/api/application-migration-service",
        "Mobile App Development": f"{BASE_URL}/api/customized-mobile-app-development",
        "Software Development": f"{BASE_URL}/api/customized-software-development",
        "DevOps Service": f"{BASE_URL}/api/dev-ops-service",
        "ETL & Data Warehouse": f"{BASE_URL}/api/etl-and-data-warehouse",
        "Managed Service": f"{BASE_URL}/api/managed-service?populate=deep",
        "Record Digitization": f"{BASE_URL}/api/record-digitization-service",
        "Tech Support": f"{BASE_URL}/api/tech-support-service"
    }
    
    # Products endpoints
    products_endpoints = {
        "EBS": f"{BASE_URL}/api/p-ebs-enterprise-business-solution",
        "Digital Corporate Banking": f"{BASE_URL}/api/p-digital-corpo-banking",
        "GIS Collateral Databank": f"{BASE_URL}/api/p-gis-based-collateral-databank?populate=deep",
        "InsightDB": f"{BASE_URL}/api/p-insightdb",
        "OSSP": f"{BASE_URL}/api/p-ossp",
        "QueuePro": f"{BASE_URL}/api/p-queue-pro",
        "Smart Delivery Platform": f"{BASE_URL}/api/p-smart-delivery-platform",
        "Visitor Management System": f"{BASE_URL}/api/p-visitor-management-system?populate=deep"
    }
    
    # Career endpoints
    career_newsrooms_url = f"{BASE_URL}/api/career-newsrooms?populate=*"
    career_perks_url = f"{BASE_URL}/api/career-perk-and-benefit"
    hiring_process_url = f"{BASE_URL}/api/c-hiring-process"
    internship_url = f"{BASE_URL}/api/c-internship-header?populate=deep"
    life_at_ba_url = f"{BASE_URL}/api/c-life-at-business-auto?populate=deep"
    voice_story_url = f"{BASE_URL}/api/c-voice-and-story"
    job_opening_url = f"{BASE_URL}/api/job-opening-header?populate=deep"
    our_culture_url = f"{BASE_URL}/api/our-culture"
    job_circular_url = f"{EBS_BASE_URL}/api/v1/job-circulars"
    job_locations_url = f"{EBS_BASE_URL}/api/v1/locations"
    
    # Contact endpoint
    contact_url = f"{BASE_URL}/api/contact?populate=*"
    
    # Clients & Partners
    clients_page_url = f"{BASE_URL}/api/clinets-page"
    client_feedback_url = f"{BASE_URL}/api/client-feedback?populate=deep"
    
    # Newsroom
    newsroom_url = f"{BASE_URL}/api/newsrooms?pagination[page]=1&pagination[pageSize]=10&sort[0]=publishedAt:desc&populate=deep"
    
    # Skill Development  
    skill_dev_url = f"{BASE_URL}/api/skill-dev?populate=deep"
    
    # Make API requests with error handling
    try:
        about_us_response = api_request(about_us_url)
    except Exception as e:
        print(f"Failed to fetch about-us: {e}")
        about_us_response = None
    
    try:
        our_mission_response = api_request(our_mission_url)
    except Exception as e:
        print(f"Failed to fetch our-mission: {e}")
        our_mission_response = None
    
    try:
        contact_response = api_request(contact_url)
    except Exception as e:
        print(f"Failed to fetch contact: {e}")
        contact_response = None
    
    try:
        clients_page_response = api_request(clients_page_url)
    except Exception as e:
        print(f"Failed to fetch clients-page: {e}")
        clients_page_response = None
    
    try:
        job_circular_response = api_request(job_circular_url)
    except Exception as e:
        print(f"Failed to fetch job-circulars: {e}")
        job_circular_response = None
    
    try:
        career_newsrooms_response = api_request(career_newsrooms_url)
    except Exception as e:
        print(f"Failed to fetch career-newsrooms: {e}")
        career_newsrooms_response = None
    
    # Fetch services data
    services_responses = {}
    for service_name, service_url in services_endpoints.items():
        try:
            services_responses[service_name] = api_request(service_url)
        except Exception as e:
            print(f"Failed to fetch {service_name}: {e}")
    
    # Fetch products data
    products_responses = {}
    for product_name, product_url in products_endpoints.items():
        try:
            products_responses[product_name] = api_request(product_url)
        except Exception as e:
            print(f"Failed to fetch {product_name}: {e}")
    
    # Check status codes
    required_responses = [
        about_us_response,
        our_mission_response,
        contact_response,
        job_circular_response,
        career_newsrooms_response
    ]
    
    # Filter out None responses and check remaining ones
    valid_responses = [r for r in required_responses if r is not None]
    all_success = all(r.status_code == 200 for r in valid_responses)
    
    if not all_success:
        print("Not all API responses are successful (200)")
        print("Warning: Some APIs failed, but continuing with available data...")

    print("Processing available data...")
    
    # Initialize database
    db = sqlite3.connect(DB_CONFIG)
    cursor = db.cursor()
    try:
        # Clear existing data
        delete_query = "DELETE FROM nlu_training_data"
        cursor.execute(delete_query)
        reset_query = "UPDATE SQLITE_SEQUENCE SET seq = 0 WHERE name = 'nlu_training_data'"
        cursor.execute(reset_query)
        db.commit()
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
        db.rollback()

    # Define navigation suggestions
    End_Suggestions_raw = ["Career", "Contact Us", "About Us", "Products", "Services"]
    End_Suggestions = json.dumps(End_Suggestions_raw)
    Home_Suggestions = json.dumps(['Home'])
    
    insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?, ?)"
    
    # ========================= ABOUT US SECTION =========================
    try:
        about_sections = {
            "About Us": []
        }
        
        # Add core about sections
        if about_us_response and about_us_response.status_code == 200:
            about_data = about_us_response.json()
            if about_data and 'data' in about_data:
                data_keys = about_data['data'].get('attributes', {})
                if 'description' in data_keys:
                    about_sections["About Us"].append("Overview")
                if 'clientSection' in data_keys and data_keys['clientSection']:
                    about_sections["About Us"].append("Clients")
                if 'awardImage' in data_keys:
                    about_sections["About Us"].append("Awards")
        
        # Add Our Mission
        if our_mission_response and our_mission_response.status_code == 200:
            our_mission_data = our_mission_response.json()
            if our_mission_data and 'data' in our_mission_data:
                about_sections["About Us"].append("Our Mission")
        
        # Add Technology and R&D (keeping from old structure)
        about_sections["About Us"].extend(["Technology", "R&D"])
        
        # Insert About Us main intent
        about_suggestions = json.dumps(about_sections["About Us"])
        about_text = '\n\n'.join(about_sections["About Us"])
        cursor.execute(insert_query, ("About Us", about_text, about_suggestions))
        
        # Insert individual about sections
        if about_us_response and about_us_response.status_code == 200:
            about_data = about_us_response.json()
            if about_data and 'data' in about_data:
                attributes = about_data['data'].get('attributes', {})
                
                # Overview/Description
                if 'description' in attributes:
                    description = remove_html_tags(attributes['description'])
                    cursor.execute(insert_query, ("Overview", description, Home_Suggestions))
        
        # Our Mission
        if our_mission_response and our_mission_response.status_code == 200:
            our_mission_data = our_mission_response.json()
            if our_mission_data and 'data' in our_mission_data:
                mission_attrs = our_mission_data['data'].get('attributes', {})
                mission_text = ""
                if 'title' in mission_attrs:
                    mission_text += f"{mission_attrs['title']}\n\n"
                if 'description' in mission_attrs:
                    mission_text += remove_html_tags(mission_attrs['description'])
                if mission_text:
                    cursor.execute(insert_query, ("Our Mission", mission_text, Home_Suggestions))
        
        # Placeholder for Technology and R&D (you can populate with specific API data if available)
        cursor.execute(insert_query, ("Technology", "Business Automation Ltd. leverages cutting-edge technology to deliver innovative IT solutions. Our technology stack includes modern frameworks, cloud infrastructure, and advanced tools to serve our clients efficiently.", Home_Suggestions))
        cursor.execute(insert_query, ("R&D", "Research and Development at Business Automation Ltd. focuses on innovation and continuous improvement. We invest in exploring new technologies and methodologies to stay ahead in the IT industry.", Home_Suggestions))
        
        db.commit()
        print("About Us section data inserted successfully")
    except Exception as e:
        print(f"Error inserting About Us data: {e}")
        db.rollback()
    
    # ========================= END ABOUT US SECTION =========================
    
    # ========================= CLIENTS SECTION =========================
    try:
        client_categories = {
            "Clients": []
        }
        
        # Extract client categories from the response
        if clients_page_response and clients_page_response.status_code == 200:
            clients_data = clients_page_response.json()
            if clients_data and 'data' in clients_data:
                attributes = clients_data['data'].get('attributes', {})
        
        # Default client categories
        client_categories["Clients"] = [
            "Government Clients",
            "Bank & Financial Institute Clients",
            "Telecom Clients",
            "Health Care Clients",
            "Others Clients"
        ]
        
        # Insert Clients main intent
        clients_suggestions = json.dumps(client_categories["Clients"])
        clients_text = '\n\n'.join(client_categories["Clients"])
        cursor.execute(insert_query, ("Clients", clients_text, clients_suggestions))
        
        # Insert placeholder data for each client category
        # Note: You may need to populate this with actual client data from your CMS
        client_categories_data = {
            "Government Clients": "Ministry of Information\n\nMinistry of Finance\n\nBangladesh Computer Council\n\nAccess to Information Programme",
            "Bank & Financial Institute Clients": "Dutch-Bangla Bank Limited\n\nPrime Bank Limited\n\nJamuna Bank Limited\n\nUnited Commercial Bank Limited\n\nSonali Bank Limited",
            "Telecom Clients": "Grameenphone Ltd\n\nBanglalink Digital Communications Ltd\n\nRobi Axiata Limited",
            "Health Care Clients": "Square Hospitals Ltd\n\nUnited Hospital\n\nApollo Hospitals Dhaka\n\nLabAid Specialized Hospital",
            "Others Clients": "City Group\n\nSquare Pharmaceuticals Ltd\n\nACI Limited\n\nBRAC"
        }
        
        for category, clients_list in client_categories_data.items():
            cursor.execute(insert_query, (category, clients_list, Home_Suggestions))
        
        db.commit()
        print("Clients section data inserted successfully")
    except Exception as e:
        print(f"Error inserting Clients data: {e}")
        db.rollback()
    
    # ========================= END CLIENTS SECTION =========================
    
    # ========================= CAREER SECTION =========================
    try:
        career_info = {
            "career": []
        }
        
        job_info_grouped = defaultdict(list)
        carerr_list = []
        
        # Process job circulars from external API
        if job_circular_response and job_circular_response.status_code == 200:
            job_data = job_circular_response.json()
            if job_data and 'data' in job_data:
                for job in job_data['data']:
                    circular_type = job.get('circular_type', 'job_circular')
                    job_title = job.get('job_title', '')
                    url = job.get('url', '#')
                    job_context = job.get('job_context', '')
                    
                    # Append job info
                    job_info_grouped[circular_type].append(
                        f"<a href='{url}'>{job_title}</a>\n\n{job_context}"
                    )
                    
                    if circular_type not in carerr_list:
                        carerr_list.append(circular_type)
                        career_info["career"].append(circular_type)
        
        # Ensure both job_circular and internship are present
        if 'job_circular' not in carerr_list:
            job_info_grouped["job_circular"].append('NAN')
            career_info["career"].append('job_circular')
        
        if 'internship' not in carerr_list:
            job_info_grouped["internship"].append('NAN')
            career_info["career"].append('internship')
        
        # Insert Career main intent
        career_suggestions = json.dumps(career_info["career"])
        career_text = '\n\n'.join(career_info["career"])
        cursor.execute(insert_query, ("Career", career_text, career_suggestions))
        
        # Insert job circular and internship data
        for circular_type, job_list in job_info_grouped.items():
            job_list_json = json.dumps(job_list)
            cursor.execute(insert_query, (circular_type, job_list_json, Home_Suggestions))
        
        # Insert Subscribe Job Announcement
        subscribe_text = "<a href='https://ba-systems.com/career#baSubscribeModal'>Subscribe Job Announcement</a>"
        cursor.execute(insert_query, ("Subscribe Job Announcement", subscribe_text, Home_Suggestions))
        
        db.commit()
        print("Career section data inserted successfully")
    except Exception as e:
        print(f"Error inserting Career data: {e}")
        db.rollback()
    
    # ========================= END CAREER SECTION =========================
    
    # ========================= CONTACT SECTION =========================
    try:
        office_dict = {"Contact us": []}
        dhaka_office = {"Dhaka Office": []}
        office_contact_dict = {}
        
        if contact_response and contact_response.status_code == 200:
            contact_data = contact_response.json()
            
            if contact_data and 'data' in contact_data:
                attributes = contact_data['data'].get('attributes', {})
                locations = attributes.get('locations', [])
                
                for location in locations:
                    office_name = location.get('location', '').strip()
                    phone = location.get('phone', '')
                    email = location.get('email', '')
                    address = location.get('address', '')
                    whatsapp = location.get('whatsapp', phone)
                    
                    # Filter offices for main contact list
                    excluded_offices = ['Anywhere in Bangladesh', 'Virtual', 'Mirpur-DOHS', 
                                       'Ashkona, Dakshinkhan', 'Bijoy nagor', 
                                       'Call Center, Uttara Dhaka, Bangladesh']
                    
                    if office_name and office_name not in excluded_offices:
                        office_dict["Contact us"].append(office_name)
                    
                    # Filter offices for Dhaka Office
                    dhaka_excluded = ['Anywhere in Bangladesh', 'Virtual', 
                                     'Corporate Office, karwan Bazar', 'Rajshahi Office', 
                                     'Hi-Tech City, kaliakair,Gazipur']
                    
                    if office_name and office_name not in dhaka_excluded:
                        dhaka_office["Dhaka Office"].append(office_name)
                    
                    # Store contact details for each office
                    if office_name:
                        contact_info = []
                        if phone:
                            contact_info.append(f"Phone: {phone}")
                        if whatsapp:
                            contact_info.append(f"WhatsApp: {whatsapp}")
                        if email:
                            contact_info.append(f"Email: {email}")
                        if address:
                            contact_info.append(f"Address: {remove_html_tags(address)}")
                        
                        office_contact_dict[office_name] = contact_info
        
        # Insert Dhaka Office
        if dhaka_office["Dhaka Office"]:
            dhaka_office_text = '\n\n'.join(dhaka_office["Dhaka Office"])
            dhaka_office_suggestions = json.dumps(dhaka_office["Dhaka Office"])
            cursor.execute(insert_query, ("Dhaka Office", dhaka_office_text, dhaka_office_suggestions))
        
        # Insert Contact Us
        if office_dict["Contact us"]:
            contact_us_text = '\n\n'.join(office_dict["Contact us"])
            office_dict["Contact us"].extend(['Dhaka Office', 'Home'])
            contact_us_suggestions = json.dumps(office_dict["Contact us"])
            cursor.execute(insert_query, ("Contact Us", contact_us_text, contact_us_suggestions))
        
        # Insert individual office contact details
        for office_name, contact_info in office_contact_dict.items():
            contact_text = '\n\n'.join(contact_info)
            cursor.execute(insert_query, (office_name.strip(), contact_text, Home_Suggestions))
        
        db.commit()
        print("Contact section data inserted successfully")
    except Exception as e:
        print(f"Error inserting Contact data: {e}")
        db.rollback()
    
    # ========================= END CONTACT SECTION =========================
    
    # ========================= PRODUCTS SECTION =========================
    try:
        product_list = {"Products": []}
        product_features = {}
        
        # Process products from Strapi API
        for product_name, product_response in products_responses.items():
            if product_response and product_response.status_code == 200:
                product_data = product_response.json()
                
                if product_data and 'data' in product_data:
                    product_list["Products"].append(product_name)
                    
                    attributes = product_data['data'].get('attributes', {})
                    
                    # Extract product description
                    description = ""
                    if 'description' in attributes:
                        description = remove_html_tags(attributes['description'])
                    elif 'titleDesc' in attributes and isinstance(attributes['titleDesc'], dict):
                        title_desc = attributes['titleDesc']
                        if 'description' in title_desc:
                            description = remove_html_tags(title_desc['description'])
                    
                    # Extract features if available
                    features_list = []
                    if 'features' in attributes and isinstance(attributes['features'], list):
                        for feature in attributes['features']:
                            if isinstance(feature, dict):
                                feature_title = feature.get('title', '')
                                feature_desc = feature.get('description', '')
                                if feature_title:
                                    features_list.append(feature_title)
                                    if feature_desc:
                                        product_features[feature_title] = remove_html_tags(feature_desc)
                    
                    # Store the main product info
                    product_info = description
                    if features_list:
                        product_info += "\n\nKey Features:\n" + "\n".join([f"- {f}" for f in features_list])
                    
                    product_features[product_name] = product_info
        
        # Insert Products main intent
        if product_list["Products"]:
            products_suggestions = json.dumps(product_list["Products"])
            products_text = '\n'.join(product_list["Products"])
            cursor.execute(insert_query, ("Products", products_text, products_suggestions))
            
            # Insert individual product details
            for product_name, product_desc in product_features.items():
                if product_desc:
                    product_suggestions = json.dumps([product_name, 'Home']) if product_name in product_list["Products"] else Home_Suggestions
                    cursor.execute(insert_query, (product_name, product_desc, product_suggestions))
            
            db.commit()
            print("Products section data inserted successfully")
    except Exception as e:
        print(f"Error inserting Products data: {e}")
        db.rollback()
    
    # ========================= END PRODUCTS SECTION =========================
    
    # ========================= SERVICES SECTION =========================
    try:
        service_list = {"Services": []}
        service_details = {}
        
        # Process services from Strapi API
        for service_name, service_response in services_responses.items():
            if service_response and service_response.status_code == 200:
                service_data = service_response.json()
                
                if service_data and 'data' in service_data:
                    service_list["Services"].append(service_name)
                    
                    attributes = service_data['data'].get('attributes', {})
                    
                    # Extract service description
                    description = ""
                    if 'description' in attributes:
                        description = remove_html_tags(attributes['description'])
                    elif 'titleDesc' in attributes and isinstance(attributes['titleDesc'], dict):
                        title_desc = attributes['titleDesc']
                        if 'title' in title_desc:
                            description = title_desc['title'] + "\n\n"
                        if 'description' in title_desc:
                            description += remove_html_tags(title_desc['description'])
                    
                    service_details[service_name] = description if description else f"We provide comprehensive {service_name} services to meet your business needs."
        
        # Insert Services main intent
        if service_list["Services"]:
            services_suggestions = json.dumps(service_list["Services"])
            services_text = '\n\n'.join(service_list["Services"])
            cursor.execute(insert_query, ("Services", services_text, services_suggestions))
            
            # Insert individual service details
            for service_name, service_desc in service_details.items():
                cursor.execute(insert_query, (service_name, service_desc, End_Suggestions))
            
            db.commit()
            print("Services section data inserted successfully")
    except Exception as e:
        print(f"Error inserting Services data: {e}")
        db.rollback()
    
    # ========================= END SERVICES SECTION =========================
    
    # Close database connection
    cursor.close()
    db.close()
    print("Data upload completed successfully!")



# Function to generate domain.yml file
def generate_domain():
    data = fetch_training_data()

    domain_data = {
        'version': '3.1.0',
        'intents': [],
        'actions': ['action_fetch_response','action_fetch_initial_suggestions','Career_response','Circular_response','contact_us_response','contact_details_response','about_us_response','about_us_details_response','Clients_response','Clients_details_response','Products_response','Products_details_response','Services_response','Services_details_response','action_show_remaining_text','action_show_products_des_remaining_text','action_show_remaining_buttons','action_show_remaining_example','Dhaka_Office_response'],
        'responses': {},
        'slots': {
            'response_text_remaining': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [
                    {
                        'type': 'from_intent',
                        'value': 'remaining_text_here',
                        'intent': ['see_more','Services_details_response']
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

if __name__ == "__main__":
    data_insert_from_api()
    generate_domain()
    generate_nlu()
    generate_stories()