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


# ========================= HELPERS =========================

@retry(wait=wait_fixed(2), stop=stop_after_attempt(3))
def api_request(api_url, params=None):
    """Make API request to Strapi CMS - no authentication needed for public endpoints"""
    try:
        response = requests.get(api_url, params=params, timeout=15)
        response.raise_for_status()
        return response
    except requests.exceptions.RequestException as e:
        print(f"API request failed for {api_url}: {e}")
        raise


def extract_rich_text(rich_text):
    """Extract plain text from Strapi v4 rich text format.
    Rich text is: [{"type":"paragraph","children":[{"text":"...","type":"text"}]}]
    """
    if isinstance(rich_text, str):
        return remove_html_tags(rich_text)
    if not isinstance(rich_text, list):
        return str(rich_text) if rich_text else ""

    parts = []
    for block in rich_text:
        if not isinstance(block, dict):
            continue
        children = block.get('children', [])
        line_parts = []
        for child in children:
            if isinstance(child, dict):
                text = child.get('text', '')
                if text:
                    line_parts.append(text)
        if line_parts:
            parts.append(''.join(line_parts))
    return '\n\n'.join(parts)


def remove_html_tags(text):
    """Remove HTML tags and clean up whitespace"""
    if isinstance(text, str):
        text = re.sub(r'<.*?>', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    return text


def safe_get(data, *keys, default=""):
    """Safely navigate nested dictionaries"""
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            return default
    return current if current is not None else default


def fetch_api_safe(url, label=""):
    """Fetch API with error handling, returns parsed JSON or None"""
    try:
        resp = api_request(url)
        if resp and resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"Failed to fetch {label or url}: {e}")
    return None


# ========================= DATA FETCHING =========================

def fetch_training_data():
    connection = sqlite3.connect(DB_CONFIG)
    cursor = connection.cursor()
    cursor.execute("SELECT intent, text FROM nlu_training_data")
    training_data = cursor.fetchall()
    cursor.close()
    connection.close()
    return training_data


# ========================= NLU GENERATION =========================

def generate_nlu():
    data = fetch_training_data()
    with open('data/nlu.yml', 'w') as file:
        file.write("version: '3.1.0'\n")
        file.write("nlu:\n")

        # Static intents
        static_intents = [
            'Home', 'see_more', 'see_more_products_des',
            'see_more_buttons', 'see_more_example', 'initial'
        ]
        for intent in static_intents:
            file.write(f"- intent: {intent}\n")
            file.write(f"  examples: |\n")
            file.write(f"    - {intent}\n")

        # Dynamic intents from DB
        for row in data:
            intent = row[0]
            file.write(f"- intent: {intent}\n")
            file.write(f"  examples: |\n")
            file.write(f"    - {intent}\n")


# ========================= STORIES GENERATION =========================

def generate_stories():
    data = fetch_training_data()
    connection = sqlite3.connect(DB_CONFIG)
    cursor = connection.cursor()
    query = "SELECT text FROM nlu_training_data WHERE intent = ?"

    # Build lookup lists for routing
    def get_list(intent_name):
        cursor.execute(query, (intent_name,))
        result = cursor.fetchone()
        if result:
            return [x.strip() for x in result[0].split('\n\n') if x.strip()]
        return []

    contact_list = get_list("Contact Us")
    about_list = get_list("About Us")
    client_list = get_list("Clients")
    service_list = get_list("Services")
    career_list = get_list("Career")

    # Products stored as \n separated
    cursor.execute(query, ("Products",))
    prod_result = cursor.fetchone()
    product_names = []
    if prod_result:
        product_names = [x.strip() for x in prod_result[0].split('\n') if x.strip()]

    cursor.close()
    connection.close()

    with open('data/stories.yml', 'w') as file:
        file.write("version: '3.1.0'\n")
        file.write("stories:\n")

        # Static stories
        static_stories = [
            ("Home_suggestions_story", "Home", "action_fetch_initial_suggestions"),
            ("initial_suggestions_story", "initial", "action_fetch_initial_suggestions"),
            ("see_more_products_des_story", "see_more_products_des", "action_show_products_des_remaining_text"),
            ("see_more_story", "see_more", "action_show_remaining_text"),
            ("see_more_buttons_story", "see_more_buttons", "action_show_remaining_buttons"),
            ("see_more_example_story", "see_more_example", "action_show_remaining_example"),
        ]
        for story_name, intent, action in static_stories:
            file.write(f"- story: {story_name}\n")
            file.write("  steps:\n")
            file.write(f"  - intent: {intent}\n")
            file.write(f"  - action: {action}\n\n")

        # Dynamic stories
        for row in data:
            intent = row[0]
            if intent == 'Career':
                action = 'Career_response'
            elif intent == 'Partnership_and_Collaboration':
                action = 'Partnership_and_Collaboration_response'
            elif intent in ('job_circular', 'internship'):
                action = 'Circular_response'
            elif intent == 'Contact Us':
                action = 'contact_us_response'
            elif intent in contact_list:
                action = 'contact_details_response'
            elif intent == 'About Us':
                action = 'about_us_response'
            elif intent in about_list and intent not in ('Clients', 'Products', 'Services', 'Career', 'Contact Us'):
                action = 'about_us_details_response'
            elif intent == 'Clients':
                action = 'Clients_response'
            elif intent in client_list:
                action = 'Clients_details_response'
            elif intent == 'Products':
                action = 'Products_response'
            elif intent in product_names:
                action = 'Products_details_response'
            elif intent == 'Services':
                action = 'Services_response'
            elif intent in service_list:
                action = 'Services_details_response'
            elif intent in career_list and intent not in ('job_circular', 'internship'):
                action = 'Career_details_response'
            else:
                action = 'action_fetch_response'

            file.write(f"- story: {intent}_story\n")
            file.write("  steps:\n")
            file.write(f"  - intent: {intent}\n")
            file.write(f"  - action: {action}\n\n")


# ========================= DOMAIN GENERATION =========================

def generate_domain():
    data = fetch_training_data()

    domain_data = {
        'version': '3.1.0',
        'intents': [
            'Home', 'initial', 'see_more', 'see_more_products_des',
            'see_more_buttons', 'see_more_example'
        ],
        'actions': [
            'action_fetch_response',
            'action_fetch_initial_suggestions',
            'Career_response',
            'Career_details_response',
            'Partnership_and_Collaboration_response',
            'Circular_response',
            'contact_us_response',
            'contact_details_response',
            'about_us_response',
            'about_us_details_response',
            'Clients_response',
            'Clients_details_response',
            'Products_response',
            'Products_details_response',
            'Services_response',
            'Services_details_response',
            'action_show_remaining_text',
            'action_show_products_des_remaining_text',
            'action_show_remaining_buttons',
            'action_show_remaining_example',
        ],
        'responses': {},
        'slots': {
            'response_text_remaining': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [{
                    'type': 'from_intent',
                    'value': 'remaining_text_here',
                    'intent': ['see_more', 'Services_details_response']
                }]
            },
            'user_products_slot': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [{
                    'type': 'from_intent',
                    'value': 'remaining_text_here',
                    'intent': ['see_more_products_des', 'action_fetch_response']
                }]
            },
            'remaining_buttons': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [{
                    'type': 'from_intent',
                    'value': 'remaining_text_here',
                    'intent': ['see_more_buttons', 'Services_response']
                }]
            },
            'back_button': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [{
                    'type': 'from_intent',
                    'value': 'remaining_text_here',
                    'intent': ['see_more_buttons', 'Services_response']
                }]
            },
            'remaining_example': {
                'type': 'text',
                'influence_conversation': False,
                'mappings': [{
                    'type': 'from_intent',
                    'value': 'remaining_text_here',
                    'intent': ['see_more_example', 'Services_response']
                }]
            }
        },
        'session_config': {
            'session_expiration_time': 60,
            'carry_over_slots_to_new_session': True,
        }
    }

    for row in data:
        intent = row[0]
        if intent not in domain_data['intents']:
            domain_data['intents'].append(intent)

    with open('domain.yml', 'w') as file:
        yaml.dump(domain_data, file, default_flow_style=False)


# ========================= MAIN DATA INSERTION =========================

def data_insert_from_api():
    print("=" * 60)
    print("Starting data fetch from APIs...")
    print("=" * 60)

    # ---- API Endpoints ----
    about_us_url = f"{BASE_URL}/api/about-us?populate=deep"
    our_mission_url = f"{BASE_URL}/api/our-mission"
    home_url = f"{BASE_URL}/api/home?populate=deep"
    clients_page_url = f"{BASE_URL}/api/clinets-page"
    partnerships_url = f"{BASE_URL}/api/partnerships-and-collaboration?populate=*"
    contact_url = f"{BASE_URL}/api/contact?populate[contactHeader][populate]=*&populate[officeLocation][populate]=*"
    job_circular_url = f"{EBS_BASE_URL}/api/v1/job-circulars"

    services_endpoints = {
        "AI-Driven Cybersecurity": f"{BASE_URL}/api/ai-driven-cybersecurity-service",
        "API Integration": f"{BASE_URL}/api/api-integration-solution",
        "Application Migration": f"{BASE_URL}/api/application-migration-service",
        "Mobile App Development": f"{BASE_URL}/api/customized-mobile-app-development",
        "Software Development": f"{BASE_URL}/api/customized-software-development",
        "DevOps Service": f"{BASE_URL}/api/dev-ops-service",
        "ETL & Data Warehouse": f"{BASE_URL}/api/etl-and-data-warehouse",
        "Managed Service": f"{BASE_URL}/api/managed-service?populate[imageHeader][populate]=headerImage&populate[servicesCards][populate]=logo&populate[flagshipStories][populate][titleDesc][populate]=*&populate[flagshipStories][populate][storiesGrids][populate]=image&populate[imageConclusion][populate]=image",
        "Record Digitization": f"{BASE_URL}/api/record-digitization-service",
        "Tech Support": f"{BASE_URL}/api/tech-support-service"
    }

    products_endpoints = {
        "EBS": f"{BASE_URL}/api/p-ebs-enterprise-business-solution",
        "Digital Corporate Banking": f"{BASE_URL}/api/p-digital-corpo-banking?populate[features][populate]=icon&populate[headerImage]=true&populate[productLogo]=true&populate[titleDescription]=true&populate[benefitsCards]=true&populate[summary]=true&populate[featureImages][populate][images]=true",
        "GIS Collateral Databank": f"{BASE_URL}/api/p-gis-based-collateral-databank?populate[0]=whyBankCards.icon&populate[1]=keyValueCards.logo&populate[2]=techModules.icon&populate[3]=headerImage&populate[4]=titleDesc&populate[5]=whyBankTitleDesc&populate[6]=howWorksPoints&populate[7]=howWorksImage.image",
        "InsightDB": f"{BASE_URL}/api/p-insightdb",
        "OSSP": f"{BASE_URL}/api/p-ossp",
        "QueuePro": f"{BASE_URL}/api/p-queue-pro",
        "Smart Delivery Platform": f"{BASE_URL}/api/p-smart-delivery-platform",
        "Visitor Management": f"{BASE_URL}/api/p-visitor-management-system?populate[0]=features.icon&populate[1]=headerImage&populate[2]=productLogo&populate[3]=titleDesc&populate[4]=howWorksCards&populate[5]=howWorksImage.image&populate[6]=whyCard&populate[7]=image"
    }

    career_endpoints = {
        "Hiring Process": f"{BASE_URL}/api/c-hiring-process",
        "Perks & Benefits": f"{BASE_URL}/api/career-perk-and-benefit",
        "Our Culture": f"{BASE_URL}/api/our-culture",
    }

    # ---- Fetch all data ----
    about_data = fetch_api_safe(about_us_url, "about-us")
    mission_data = fetch_api_safe(our_mission_url, "our-mission")
    home_data = fetch_api_safe(home_url, "home")
    clients_page_data = fetch_api_safe(clients_page_url, "clinets-page")
    partnerships_data = fetch_api_safe(partnerships_url, "partnerships-and-collaboration")
    contact_data = fetch_api_safe(contact_url, "contact")
    job_circular_data = fetch_api_safe(job_circular_url, "job-circulars")

    services_data = {}
    for name, url in services_endpoints.items():
        services_data[name] = fetch_api_safe(url, name)

    products_data = {}
    for name, url in products_endpoints.items():
        products_data[name] = fetch_api_safe(url, name)

    career_data = {}
    for name, url in career_endpoints.items():
        career_data[name] = fetch_api_safe(url, name)

    # ---- Init database ----
    db = sqlite3.connect(DB_CONFIG)
    cursor = db.cursor()
    try:
        cursor.execute("DELETE FROM nlu_training_data")
        cursor.execute("UPDATE SQLITE_SEQUENCE SET seq = 0 WHERE name = 'nlu_training_data'")

        # Create product_details table for rich structured product data
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS product_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT NOT NULL UNIQUE,
                title TEXT,
                subtitle TEXT,
                description TEXT,
                features TEXT,
                modules TEXT,
                highlights TEXT,
                ideal_for TEXT,
                how_it_works TEXT,
                benefits TEXT,
                extra_info TEXT
            )
        """)
        cursor.execute("DELETE FROM product_details")

        db.commit()
    except sqlite3.Error as e:
        print(f"DB init error: {e}")
        db.rollback()

    # Navigation suggestions
    End_Suggestions = json.dumps(["Career", "Contact Us", "About Us", "Products", "Services", "Our Clients"])
    Home_Suggestions = json.dumps(['Home'])
    insert_query = "INSERT INTO nlu_training_data (intent, text, suggestions) VALUES (?, ?, ?)"

    # ========================= ABOUT US SECTION =========================
    try:
        about_sections = []
        d = safe_get(about_data, 'data')

        # Extract sub-sections from about-us API
        if d:
            our_story = safe_get(d, 'ourStory')
            if our_story:
                story_title = safe_get(our_story, 'title', default='')
                story_subtitle = safe_get(our_story, 'subtitle', default='')
                story_desc = safe_get(our_story, 'description', default='')
                story_text = ""
                if story_title:
                    story_text += story_title
                if story_subtitle:
                    story_text += f"\n{story_subtitle}"
                if story_desc:
                    desc_text = extract_rich_text(story_desc) if isinstance(story_desc, list) else remove_html_tags(str(story_desc))
                    story_text += f"\n\n{desc_text}"
                if story_text.strip():
                    about_sections.append("Our Story")
                    cursor.execute(insert_query, ("Our Story", story_text.strip(), End_Suggestions))

            our_people = safe_get(d, 'ourPeople')
            if our_people:
                people_title = safe_get(our_people, 'title', default='')
                people_subtitle = safe_get(our_people, 'subtitle', default='')
                people_desc = safe_get(our_people, 'description', default='')
                people_text = ""
                if people_title:
                    people_text += people_title
                if people_subtitle:
                    people_text += f"\n{people_subtitle}"
                if people_desc:
                    desc_text = extract_rich_text(people_desc) if isinstance(people_desc, list) else remove_html_tags(str(people_desc))
                    people_text += f"\n\n{desc_text}"
                if people_text.strip():
                    about_sections.append("Our People")
                    cursor.execute(insert_query, ("Our People", people_text.strip(), End_Suggestions))

        # Extract from our-mission API
        md = safe_get(mission_data, 'data')
        if md:
            mission_info = safe_get(md, 'ourMission')
            if mission_info:
                m_title = safe_get(mission_info, 'title', default='')
                m_subtitle = safe_get(mission_info, 'subtitle', default='')
                m_desc = safe_get(mission_info, 'description', default='')
                mission_text = ""
                if m_title:
                    mission_text += m_title
                if m_subtitle:
                    mission_text += f"\n{m_subtitle}"
                if m_desc:
                    desc_text = extract_rich_text(m_desc) if isinstance(m_desc, list) else remove_html_tags(str(m_desc))
                    mission_text += f"\n\n{desc_text}"
                # Add mission cards
                mission_cards = safe_get(md, 'missionCards', default=[])
                if isinstance(mission_cards, list):
                    for card in mission_cards:
                        card_title = safe_get(card, 'title', default='')
                        card_desc = safe_get(card, 'description', default='')
                        if card_title:
                            card_text = extract_rich_text(card_desc) if isinstance(card_desc, list) else remove_html_tags(str(card_desc))
                            mission_text += f"\n\n{card_title}: {card_text}"
                if mission_text.strip():
                    about_sections.append("Our Mission")
                    cursor.execute(insert_query, ("Our Mission", mission_text.strip(), End_Suggestions))

            # Awards & Honors
            honors = safe_get(md, 'honorsInspire')
            if honors:
                h_title = safe_get(honors, 'title', default='')
                h_subtitle = safe_get(honors, 'subtitle', default='')
                h_desc = safe_get(honors, 'description', default='')
                honors_text = ""
                if h_title:
                    honors_text += h_title
                if h_subtitle:
                    honors_text += f"\n{h_subtitle}"
                if h_desc:
                    desc_text = extract_rich_text(h_desc) if isinstance(h_desc, list) else remove_html_tags(str(h_desc))
                    honors_text += f"\n\n{desc_text}"
                if honors_text.strip():
                    about_sections.append("Awards & Honors")
                    cursor.execute(insert_query, ("Awards & Honors", honors_text.strip(), End_Suggestions))

        # Insert About Us main entry
        if about_sections:
            about_text = '\n\n'.join(about_sections)
            about_suggestions = json.dumps(about_sections)
            cursor.execute(insert_query, ("About Us", about_text, about_suggestions))
        else:
            about_sections = ["Our Story", "Our Mission"]
            cursor.execute(insert_query, ("About Us", '\n\n'.join(about_sections), json.dumps(about_sections)))

        db.commit()
        print(f"[OK] About Us: {len(about_sections)} sub-sections")
    except Exception as e:
        print(f"[ERROR] About Us: {e}")
        db.rollback()

    # ========================= CLIENTS SECTION =========================
    try:
        client_names = []

        # Primary source: clinets-page API
        cp = safe_get(clients_page_data, 'data')
        if cp:
            client_sections = safe_get(cp, 'clientSections', default=[])
            if isinstance(client_sections, list):
                for section in client_sections:
                    image_desc = safe_get(section, 'imageDesc', default=[])
                    if not isinstance(image_desc, list):
                        continue
                    for item in image_desc:
                        desc_blocks = safe_get(item, 'description', default=[])
                        client_name = extract_rich_text(desc_blocks).strip()
                        if client_name:
                            client_names.append(client_name)

        # Fallback source: home API logos if clinets-page data is unavailable
        if not client_names:
            hd = safe_get(home_data, 'data')
            if hd:
                clients_images = safe_get(hd, 'clientsImages', default={})
                images = safe_get(clients_images, 'images', default=[])
                if isinstance(images, list):
                    for img in images:
                        name = safe_get(img, 'name', default='')
                        if name:
                            clean_name = name.replace('.webp', '').replace('.png', '').replace('.jpg', '')
                            clean_name = clean_name.replace('-', ' ').replace('_', ' ').strip()
                            if clean_name:
                                client_names.append(clean_name)

        # Deduplicate while keeping order
        if client_names:
            client_names = list(dict.fromkeys(client_names))

        # Independent top-level option requested by user
        if client_names:
            cursor.execute(insert_query, ("Our Clients", '\n\n'.join(client_names), Home_Suggestions))

        if client_names:
            govt_clients = []
            bank_clients = []
            intl_clients = []
            other_clients = []

            govt_keywords = ['ministry', 'board', 'council', 'rajuk', 'bida', 'a2i', 'desco', 'btrc']
            bank_keywords = ['bank', 'idlc', 'ific', 'scb', 'dbbl', 'mtb']
            intl_keywords = ['world bank', 'undp', 'jika', 'ifc', 'gain', 'british council']

            for name in client_names:
                name_lower = name.lower()
                if any(kw in name_lower for kw in intl_keywords):
                    intl_clients.append(name)
                elif any(kw in name_lower for kw in govt_keywords):
                    govt_clients.append(name)
                elif any(kw in name_lower for kw in bank_keywords):
                    bank_clients.append(name)
                else:
                    other_clients.append(name)

            categories = {}
            if govt_clients:
                categories["Government Clients"] = govt_clients
            if bank_clients:
                categories["Bank & Financial Clients"] = bank_clients
            if intl_clients:
                categories["International Partners"] = intl_clients
            if other_clients:
                categories["Other Clients"] = other_clients

            cat_names = list(categories.keys())
            cursor.execute(insert_query, ("Clients", '\n\n'.join(cat_names), json.dumps(cat_names)))

            for cat_name, members in categories.items():
                cursor.execute(insert_query, (cat_name, '\n\n'.join(members), Home_Suggestions))
        else:
            cat_names = ["Government Clients", "Bank & Financial Clients", "International Partners"]
            cursor.execute(insert_query, ("Clients", '\n\n'.join(cat_names), json.dumps(cat_names)))
            cursor.execute(insert_query, ("Government Clients", "Bangladesh Government Agencies and Ministries", Home_Suggestions))
            cursor.execute(insert_query, ("Bank & Financial Clients", "Leading Banks and Financial Institutions", Home_Suggestions))
            cursor.execute(insert_query, ("International Partners", "International Development Organizations", Home_Suggestions))

        db.commit()
        print(f"[OK] Clients: {len(client_names)} clients categorized")
    except Exception as e:
        print(f"[ERROR] Clients: {e}")
        db.rollback()

    # ========================= PARTNERSHIP & COLLABORATION SECTION =========================
    try:
        partnership_text_parts = []
        pdata = safe_get(partnerships_data, 'data')

        def normalize_text(value):
            """Normalize mixed rich/plain text fields from API."""
            if isinstance(value, list):
                value = extract_rich_text(value)
            else:
                value = remove_html_tags(str(value or ""))

            value = str(value or "")
            value = re.sub(r"\r\n?", "\n", value)
            value = re.sub(r"[ \t]+", " ", value)
            value = re.sub(r"\n{3,}", "\n\n", value)
            return value.strip()

        def add_section(title, body):
            title = normalize_text(title)
            body = normalize_text(body)
            if title and body:
                partnership_text_parts.append(f"{title}\n{body}")
            elif title:
                partnership_text_parts.append(title)
            elif body:
                partnership_text_parts.append(body)

        if isinstance(pdata, dict) and pdata:
            # Header
            hdr = safe_get(pdata, 'imageHeader')
            if isinstance(hdr, dict):
                add_section(
                    safe_get(hdr, 'title', default='Partnership & Collaboration'),
                    safe_get(hdr, 'description', default='')
                )

            # Intro description
            intro_desc = normalize_text(safe_get(pdata, 'description', default=''))
            if intro_desc:
                partnership_text_parts.append(f"Overview\n{intro_desc}")

            # How we can help
            how_help = safe_get(pdata, 'howWeCanHelp')
            if isinstance(how_help, dict):
                add_section(
                    safe_get(how_help, 'title', default='How We Can Help'),
                    safe_get(how_help, 'richDesc', default=[])
                )

            help_options = safe_get(pdata, 'helpTextOptions', default=[])
            if isinstance(help_options, list) and help_options:
                lines = ["Key Support Areas:"]
                for item in help_options:
                    t = normalize_text(safe_get(item, 'title', default=''))
                    d = normalize_text(safe_get(item, 'richDesc', default=[]))
                    if t and d:
                        lines.append(f"- {t}: {d}")
                    elif t:
                        lines.append(f"- {t}")
                partnership_text_parts.append("\n".join(lines))

            # Trusted partner block + stats
            trusted = safe_get(pdata, 'trustedPartner')
            if isinstance(trusted, dict):
                add_section(
                    safe_get(trusted, 'title', default='What Makes Us a Trusted Partner'),
                    safe_get(trusted, 'richDesc', default=[])
                )

            stats = safe_get(pdata, 'trustedPartnerStats', default=[])
            if isinstance(stats, list) and stats:
                stat_lines = ["Trusted Partner Highlights:"]
                for st in stats:
                    st_t = normalize_text(safe_get(st, 'title', default=''))
                    st_d = normalize_text(safe_get(st, 'description', default=[]))
                    if st_t and st_d:
                        stat_lines.append(f"- {st_t}: {st_d}")
                    elif st_t:
                        stat_lines.append(f"- {st_t}")
                partnership_text_parts.append("\n".join(stat_lines))

            # Track record
            track = safe_get(pdata, 'trackRecordTexts', default=[])
            if isinstance(track, list) and track:
                tr_lines = ["Our Track Record:"]
                for tr in track:
                    tr_d = normalize_text(safe_get(tr, 'description', default=[]))
                    if tr_d:
                        tr_lines.append(f"- {tr_d}")
                partnership_text_parts.append("\n".join(tr_lines))

            # Collaboration model
            collab = safe_get(pdata, 'collaborateWithYou')
            if isinstance(collab, dict):
                add_section(
                    safe_get(collab, 'title', default='How We Can Collaborate With You'),
                    safe_get(collab, 'richDesc', default=[])
                )

            collab_opts = safe_get(pdata, 'collaborateOptions', default=[])
            if isinstance(collab_opts, list) and collab_opts:
                co_lines = ["Partnership Models:"]
                for co in collab_opts:
                    co_t = normalize_text(safe_get(co, 'title', default=''))
                    co_d = normalize_text(safe_get(co, 'description', default=[]))
                    if co_t and co_d:
                        co_lines.append(f"- {co_t}: {co_d}")
                    elif co_t:
                        co_lines.append(f"- {co_t}")
                partnership_text_parts.append("\n".join(co_lines))

            conclusion = normalize_text(safe_get(pdata, 'conclusion', default=''))
            if conclusion:
                partnership_text_parts.append(f"Conclusion\n{conclusion}")

        partnership_text = "\n\n".join([p for p in partnership_text_parts if p and p.strip()])
        if not partnership_text:
            partnership_text = "Partnership & Collaboration information is currently being updated."

        cursor.execute(insert_query, ("Partnership_and_Collaboration", partnership_text, End_Suggestions))
        db.commit()
        print("[OK] Partnership & Collaboration: content inserted")
    except Exception as e:
        print(f"[ERROR] Partnership & Collaboration: {e}")
        db.rollback()

    # ========================= CAREER SECTION =========================
    try:
        career_options = []
        job_info_grouped = defaultdict(list)

        # Process job circulars from external API
        if job_circular_data and 'data' in job_circular_data:
            for job in job_circular_data['data']:
                circular_type = job.get('circular_type', 'job_circular')
                job_title = job.get('job_title', '')
                url = job.get('url')
                job_id = job.get('id')
                if (not url or str(url).strip().lower() in ('none', 'null', '#')) and job_id:
                    # API returns null url for many jobs; build website details route from job id.
                    url = f"https://ba-systems.com/job-details/{job_id}"
                job_context = job.get('job_context', '')
                if url and str(url).strip() and str(url).strip().lower() not in ('none', 'null', '#'):
                    job_info_grouped[circular_type].append(
                        f"<a href='{url}'>{job_title}</a>\n\n{job_context}"
                    )
                else:
                    job_info_grouped[circular_type].append(
                        f"{job_title}\n\n{job_context}"
                    )

        # Ensure both types exist
        if 'job_circular' not in job_info_grouped:
            job_info_grouped["job_circular"].append('NAN')
        if 'internship' not in job_info_grouped:
            job_info_grouped["internship"].append('NAN')

        career_options.extend(["job_circular", "internship"])

        # Insert job/internship data
        for circular_type, job_list in job_info_grouped.items():
            cursor.execute(insert_query, (circular_type, json.dumps(job_list), Home_Suggestions))

        # Hiring Process
        hp_data = career_data.get("Hiring Process")
        if hp_data:
            hp_d = safe_get(hp_data, 'data')
            cards = safe_get(hp_d, 'hiringProcessCards', default=[])
            if isinstance(cards, list) and cards:
                hp_text_parts = []
                for card in cards:
                    title = safe_get(card, 'title', default='')
                    desc = safe_get(card, 'description', default='')
                    if title and desc:
                        hp_text_parts.append(f"{title}: {desc}")
                if hp_text_parts:
                    career_options.append("Hiring Process")
                    cursor.execute(insert_query, ("Hiring Process", '\n\n'.join(hp_text_parts), End_Suggestions))

        # Perks & Benefits
        pb_data = career_data.get("Perks & Benefits")
        if pb_data:
            pb_d = safe_get(pb_data, 'data')
            working_at = safe_get(pb_d, 'workingAt')
            working_cards = safe_get(pb_d, 'workingAtCards', default=[])
            pb_text = ""
            if working_at:
                wa_title = safe_get(working_at, 'title', default='')
                wa_desc = safe_get(working_at, 'richDesc', default='')
                if wa_title:
                    pb_text += wa_title
                if wa_desc:
                    pb_text += f"\n\n{extract_rich_text(wa_desc)}"
            if isinstance(working_cards, list):
                for card in working_cards:
                    card_desc = safe_get(card, 'description', default='')
                    if card_desc:
                        pb_text += f"\n\n- {extract_rich_text(card_desc)}"
            if pb_text.strip():
                career_options.append("Perks & Benefits")
                cursor.execute(insert_query, ("Perks & Benefits", pb_text.strip(), End_Suggestions))

        # Our Culture
        oc_data = career_data.get("Our Culture")
        if oc_data:
            oc_d = safe_get(oc_data, 'data')
            culture_section = safe_get(oc_d, 'ourCulture')
            culture_cards = safe_get(oc_d, 'cultureCards', default=[])
            core_values = safe_get(oc_d, 'ourCoreValues', default=[])
            oc_text = ""
            if culture_section:
                oc_title = safe_get(culture_section, 'title', default='')
                oc_desc = safe_get(culture_section, 'richDesc', default='')
                if oc_title:
                    oc_text += oc_title
                if oc_desc:
                    oc_text += f"\n\n{extract_rich_text(oc_desc)}"
            if isinstance(culture_cards, list):
                for card in culture_cards:
                    card_title = safe_get(card, 'title', default='')
                    card_desc = safe_get(card, 'description', default='')
                    if card_title:
                        oc_text += f"\n\n{card_title}: {card_desc}"
            if isinstance(core_values, list):
                oc_text += "\n\nCore Values:"
                for val in core_values:
                    v_title = safe_get(val, 'title', default='')
                    v_desc = safe_get(val, 'description', default='')
                    if v_title:
                        oc_text += f"\n- {v_title}: {v_desc}"
            if oc_text.strip():
                career_options.append("Our Culture")
                cursor.execute(insert_query, ("Our Culture", oc_text.strip(), End_Suggestions))

        # Career main entry
        career_text = '\n\n'.join(career_options)
        career_suggestions = json.dumps(career_options)
        cursor.execute(insert_query, ("Career", career_text, career_suggestions))

        # Subscribe Job Announcement
        subscribe_text = "<a href='https://ba-systems.com/career#baSubscribeModal'>Subscribe Job Announcement</a>"
        cursor.execute(insert_query, ("Subscribe Job Announcement", subscribe_text, Home_Suggestions))

        db.commit()
        print(f"[OK] Career: {len(career_options)} sub-options")
    except Exception as e:
        print(f"[ERROR] Career: {e}")
        db.rollback()

    # ========================= CONTACT SECTION =========================
    try:
        office_names = []
        office_details = {}

        if contact_data:
            cd = safe_get(contact_data, 'data')
            locations = safe_get(cd, 'officeLocation', default=[])

            if isinstance(locations, list):
                for loc in locations:
                    name = safe_get(loc, 'name', default='').strip().replace('\n', '')
                    address = safe_get(loc, 'location', default='')
                    phone = safe_get(loc, 'phone', default='')
                    email = safe_get(loc, 'email', default='')
                    whatsapp = safe_get(loc, 'whatsAppNumber', default='')

                    if name:
                        office_names.append(name)
                        details = []
                        if address:
                            details.append(f"Address: {address}")
                        if phone:
                            details.append(f"Phone: {phone}")
                        if email:
                            details.append(f"Email: {email}")
                        if whatsapp:
                            details.append(f"WhatsApp: {whatsapp}")
                        office_details[name] = '\n\n'.join(details)

        if office_names:
            contact_text = '\n\n'.join(office_names)
            contact_sugg = office_names + ['Home']
            cursor.execute(insert_query, ("Contact Us", contact_text, json.dumps(contact_sugg)))

            for office_name, details in office_details.items():
                cursor.execute(insert_query, (office_name, details, End_Suggestions))
        else:
            cursor.execute(insert_query, ("Contact Us",
                "Business Office\n\nInnovation & Operational Hub\n\nSoftware Development Unit\n\nAssembling & Manufacturing Unit\n\nCorporate Office",
                json.dumps(["Business Office", "Innovation & Operational Hub", "Software Development Unit",
                             "Assembling & Manufacturing Unit", "Corporate Office", "Home"])))

        db.commit()
        print(f"[OK] Contact: {len(office_names)} offices")
    except Exception as e:
        print(f"[ERROR] Contact: {e}")
        db.rollback()

    # ========================= PRODUCTS SECTION =========================
    try:
        product_names = []
        product_insert_query = """
            INSERT INTO product_details
            (product_name, title, subtitle, description, features, modules, highlights, ideal_for, how_it_works, benefits, extra_info)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        for product_name, pdata in products_data.items():
            if not pdata:
                continue
            pd = safe_get(pdata, 'data')
            if not pd:
                continue

            title = ""
            subtitle = ""
            description = ""
            features = []
            modules = []
            highlights = []
            ideal_for = []
            how_it_works = []
            benefits = []
            extra_info = []

            # ---- Extract title/subtitle/description from various structures ----
            for desc_key in ['productDesc', 'titleDesc', 'headerDesc', 'titleDescription', 'headerDescription']:
                td = safe_get(pd, desc_key)
                if td and isinstance(td, dict):
                    if not title:
                        title = safe_get(td, 'title', default='')
                    if not subtitle:
                        subtitle = safe_get(td, 'subtitle', default='')
                    if not description:
                        desc = safe_get(td, 'description', default='')
                        if desc:
                            description = extract_rich_text(desc) if isinstance(desc, list) else remove_html_tags(str(desc))

            # ---- Extract features from featureCards ----
            for feat_key in ['featureCards']:
                items = safe_get(pd, feat_key, default=[])
                if isinstance(items, list):
                    for item in items:
                        ft = safe_get(item, 'title', default='')
                        fd = safe_get(item, 'description', default='')
                        if ft:
                            fd_text = extract_rich_text(fd) if isinstance(fd, list) else remove_html_tags(str(fd)) if fd else ''
                            features.append({"title": ft, "description": fd_text})

            # Also extract from 'features' key (Visitor Management uses this)
            feat_items = safe_get(pd, 'features', default=[])
            if isinstance(feat_items, list):
                for item in feat_items:
                    fo = safe_get(item, 'featureOption', default='')
                    if fo:
                        features.append({"title": fo, "description": ""})

            # ---- Extract modules ----
            for mod_key in ['modulePoints', 'techModules']:
                items = safe_get(pd, mod_key, default=[])
                if isinstance(items, list):
                    for item in items:
                        pts = safe_get(item, 'points', default='') or safe_get(item, 'featureOption', default='')
                        if pts:
                            modules.append(pts)

            # modulesCards (InsightDB style - title + description)
            mod_cards = safe_get(pd, 'modulesCards', default=[])
            if isinstance(mod_cards, list):
                for mc in mod_cards:
                    mc_title = safe_get(mc, 'title', default='')
                    mc_desc = safe_get(mc, 'description', default='')
                    if mc_title:
                        mc_text = extract_rich_text(mc_desc) if isinstance(mc_desc, list) else remove_html_tags(str(mc_desc)) if mc_desc else ''
                        modules.append(f"{mc_title}: {mc_text}" if mc_text else mc_title)

            # ---- Extract highlights ----
            hp_items = safe_get(pd, 'highlightPoints', default=[])
            if isinstance(hp_items, list):
                for item in hp_items:
                    pts = safe_get(item, 'points', default='')
                    if pts:
                        highlights.append(pts)

            # keyValueCards (GIS)
            kv_cards = safe_get(pd, 'keyValueCards', default=[])
            if isinstance(kv_cards, list):
                for kv in kv_cards:
                    kv_title = safe_get(kv, 'title', default='')
                    kv_desc = safe_get(kv, 'description', default='')
                    if kv_title:
                        kv_text = extract_rich_text(kv_desc) if isinstance(kv_desc, list) else remove_html_tags(str(kv_desc)) if kv_desc else ''
                        highlights.append(f"{kv_title}: {kv_text}" if kv_text else kv_title)

            # ---- Ideal for ----
            for ideal_key in ['IdealForCards', 'idealForCards', 'applicableOptions']:
                items = safe_get(pd, ideal_key, default=[])
                if isinstance(items, list):
                    for item in items:
                        fo = safe_get(item, 'featureOption', default='')
                        if fo:
                            ideal_for.append(fo)

            # ---- How it works ----
            hw_items = safe_get(pd, 'howWorksPoints', default=[])
            if isinstance(hw_items, list):
                for item in hw_items:
                    pts = safe_get(item, 'points', default='')
                    if pts:
                        how_it_works.append(pts)

            hw_cards = safe_get(pd, 'howWorksCards', default=[])
            if isinstance(hw_cards, list):
                for card in hw_cards:
                    ct = safe_get(card, 'title', default='')
                    cd_val = safe_get(card, 'richDesc', default='')
                    if ct:
                        cd_text = extract_rich_text(cd_val) if isinstance(cd_val, list) else remove_html_tags(str(cd_val)) if cd_val else ''
                        how_it_works.append(f"{ct}: {cd_text}" if cd_text else ct)

            # ---- Benefits / Why cards ----
            for why_key in ['whyBankCards', 'whyInsightdbCards', 'whyOSSCards', 'whyCard', 'benefitClass', 'benefitsCards']:
                items = safe_get(pd, why_key, default=[])
                if isinstance(items, list):
                    for item in items:
                        bt = safe_get(item, 'title', default='') or safe_get(item, 'featureOption', default='')
                        bd = safe_get(item, 'description', default='') or safe_get(item, 'richDesc', default='')
                        if bt:
                            bd_text = extract_rich_text(bd) if isinstance(bd, list) else remove_html_tags(str(bd)) if bd else ''
                            benefits.append({"title": bt, "description": bd_text})

            # ---- Extra info (use cases, add-ons, deployment, AI analytics) ----
            for extra_key in ['useCaseCards', 'addOnsCards', 'deploymentOptions', 'aiAnalyticsCards']:
                items = safe_get(pd, extra_key, default=[])
                if isinstance(items, list) and items:
                    section_name = extra_key.replace('Cards', '').replace('Options', '')
                    section_name = re.sub(r'([A-Z])', r' \1', section_name).strip().title()
                    for item in items:
                        et = safe_get(item, 'title', default='')
                        ed = safe_get(item, 'description', default='') or safe_get(item, 'richDesc', default='')
                        if et:
                            ed_text = extract_rich_text(ed) if isinstance(ed, list) else remove_html_tags(str(ed)) if ed else ''
                            extra_info.append({"section": section_name, "title": et, "description": ed_text})

            # whyBankConclusion (GIS)
            conclusion = safe_get(pd, 'whyBankConclusion', default='')
            if conclusion:
                extra_info.append({"section": "Summary", "title": "Conclusion", "description": remove_html_tags(str(conclusion))})

            # Generic summary block (used by Digital Corporate Banking)
            summary = safe_get(pd, 'summary', default='')
            if isinstance(summary, dict):
                s_title = safe_get(summary, 'title', default='')
                s_desc = safe_get(summary, 'description', default='') or safe_get(summary, 'richDesc', default='')
                s_desc_text = extract_rich_text(s_desc) if isinstance(s_desc, list) else remove_html_tags(str(s_desc)) if s_desc else ''
                if s_title or s_desc_text:
                    extra_info.append({"section": "Summary", "title": s_title or "Overview", "description": s_desc_text})
            elif summary:
                extra_info.append({"section": "Summary", "title": "Overview", "description": remove_html_tags(str(summary))})

            # Fallback for sparse APIs (e.g., p-digital-corpo-banking currently returns publishStatus only)
            if product_name == "Digital Corporate Banking" and not (title or description or features or modules):
                title = "Digital Corporate Banking"
                description = "Digital Corporate Banking solution details will be published soon. Please use View Details or contact us for the latest information."

            # Only add product if we have meaningful content
            if title or description or features or modules:
                product_names.append(product_name)

                # Build a combined text for the nlu_training_data (for story routing)
                combined_text = title
                if subtitle:
                    combined_text += f"\n{subtitle}"
                if description:
                    combined_text += f"\n\n{description}"

                cursor.execute(insert_query, (product_name, combined_text.strip() if combined_text else product_name, End_Suggestions))

                # Insert rich structured data into product_details
                cursor.execute(product_insert_query, (
                    product_name,
                    title or product_name,
                    subtitle or '',
                    description or '',
                    json.dumps(features) if features else '[]',
                    json.dumps(modules) if modules else '[]',
                    json.dumps(highlights) if highlights else '[]',
                    json.dumps(ideal_for) if ideal_for else '[]',
                    json.dumps(how_it_works) if how_it_works else '[]',
                    json.dumps(benefits) if benefits else '[]',
                    json.dumps(extra_info) if extra_info else '[]'
                ))

        # Insert Products main entry
        if product_names:
            cursor.execute(insert_query, ("Products", '\n'.join(product_names), json.dumps(product_names)))

        db.commit()
        print(f"[OK] Products: {len(product_names)} products with rich details")
    except Exception as e:
        print(f"[ERROR] Products: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()

    # ========================= SERVICES SECTION =========================
    try:
        service_names = []
        service_details_map = {}

        def to_text(value):
            if isinstance(value, list):
                return extract_rich_text(value)
            if isinstance(value, str):
                return remove_html_tags(value)
            if value is None:
                return ""
            return remove_html_tags(str(value))

        def object_to_text(obj):
            if not isinstance(obj, dict):
                return ""
            t = to_text(safe_get(obj, 'title', default=''))
            s = to_text(safe_get(obj, 'subtitle', default=''))
            d = to_text(safe_get(obj, 'description', default='')) or to_text(safe_get(obj, 'richDesc', default=''))
            chunks = [x for x in [t, s, d] if x]
            return "\n".join(chunks)

        def list_points(items):
            points = []
            if not isinstance(items, list):
                return points
            for item in items:
                if isinstance(item, dict):
                    title = to_text(safe_get(item, 'title', default='')) or to_text(safe_get(item, 'featureOption', default=''))
                    desc = to_text(safe_get(item, 'description', default='')) or to_text(safe_get(item, 'richDesc', default='')) or to_text(safe_get(item, 'points', default=''))
                    if title and desc and desc != title:
                        points.append(f"{title}: {desc}")
                    elif title:
                        points.append(title)
                    elif desc:
                        points.append(desc)
                else:
                    val = to_text(item)
                    if val:
                        points.append(val)
            return points

        for service_name, sdata in services_data.items():
            if not sdata:
                continue
            sd = safe_get(sdata, 'data')
            if not sd:
                continue

            description = ""
            sections = []

            # Header + core overview
            ih = safe_get(sd, 'imageHeader')
            if ih:
                title = safe_get(ih, 'title', default='')
                subtitle = safe_get(ih, 'description', default='')
                header = ""
                if title:
                    header = title
                if subtitle:
                    header += f"\n{subtitle}"
                if header:
                    sections.append(header)

            overview = to_text(safe_get(sd, 'description', default=''))
            if overview:
                sections.append(overview)

            # Important descriptive blocks
            for block_key in [
                'whyCyberSecurity', 'conclusion', 'managedServicesDesc', 'specialServiceDesc_1',
                'specialServiceDesc_2', 'coCreationConclusion', 'coCreaConclusion', 'aiCoreDesc'
            ]:
                block_text = to_text(safe_get(sd, block_key, default=''))
                if block_text:
                    sections.append(block_text)

            for block_obj in [
                'APIIntePartnerDesc', 'ETLIntePartnerDesc', 'migrationImageDesc',
                'aiAtCoreEvery', 'coCreationDesc', 'coCreationDescImage', 'tech_info'
            ]:
                obj_text = object_to_text(safe_get(sd, block_obj))
                if obj_text:
                    sections.append(obj_text)

            # Bullet-style detail sections from cards/lists
            list_mappings = [
                ('servicesCard', 'Service Offerings'),
                ('servicesCards', 'Service Offerings'),
                ('ourClientsCards', 'Client Scope'),
                ('migrationOptions', 'Migration Options'),
                ('keyFeatures', 'Key Features'),
                ('weDevPoints', 'What We Develop'),
                ('aiPoints', 'AI Capabilities'),
                ('AICorePoints', 'AI Core Capabilities'),
                ('coCreationPoints', 'Co-Creation Approach'),
                ('coCreationCards', 'Co-Creation Approach'),
                ('weBuildCards', 'What We Build'),
                ('keyFeatureCards', 'Key Features'),
                ('tools_tech', 'Tools & Technologies'),
                ('devOpsServices', 'DevOps Services'),
                ('forDevopsOptions', 'Why DevOps'),
                ('specialServiceCards', 'Special Services'),
                ('specialServiceCards_2', 'Special Services'),
                ('systemIntegration', 'System Integration'),
                ('techUsedGrids', 'Technologies Used'),
                ('whyChooseCards', 'Why Choose This Service'),
                ('ServicesGrids', 'Support Services'),
                ('techPoints', 'Technical Support Coverage'),
            ]

            for key, label in list_mappings:
                pts = list_points(safe_get(sd, key, default=[]))
                if pts:
                    max_items = 12 if len(pts) > 12 else len(pts)
                    sec = f"{label}:\n" + "\n".join([f"- {p}" for p in pts[:max_items]])
                    if len(pts) > max_items:
                        sec += f"\n- ...and {len(pts) - max_items} more"
                    sections.append(sec)

            # Managed service flagship stories (nested structure)
            flagship = safe_get(sd, 'flagshipStories', default=[])
            if isinstance(flagship, list) and flagship:
                story_lines = []
                for st in flagship:
                    td = object_to_text(safe_get(st, 'titleDesc'))
                    if td:
                        story_lines.append(td)
                    grids = list_points(safe_get(st, 'storiesGrids', default=[]))
                    for g in grids[:6]:
                        story_lines.append(f"- {g}")
                if story_lines:
                    sections.append("Flagship Stories:\n" + "\n".join(story_lines[:20]))

            description = "\n\n".join([s for s in sections if s and s.strip()])

            if description and description.strip():
                service_names.append(service_name)
                service_details_map[service_name] = description.strip()

        # Insert Services main entry
        if service_names:
            cursor.execute(insert_query, ("Services", '\n\n'.join(service_names), json.dumps(service_names)))

            for sname, sdesc in service_details_map.items():
                cursor.execute(insert_query, (sname, sdesc, End_Suggestions))

        db.commit()
        print(f"[OK] Services: {len(service_names)} services")
    except Exception as e:
        print(f"[ERROR] Services: {e}")
        db.rollback()

    # Close database
    cursor.close()
    db.close()
    print("=" * 60)
    print("Data upload completed successfully!")
    print("=" * 60)


# ========================= ENTRY POINT =========================

if __name__ == "__main__":
    data_insert_from_api()
    generate_domain()
    generate_nlu()
    generate_stories()
