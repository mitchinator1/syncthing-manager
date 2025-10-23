import os
import json
import time
from flask import Flask, send_from_directory, request, jsonify
from flask_cors import CORS
import requests

# --- CONFIGURATION (MUST use Environment Variables) ---
# We terminate the app if these secure keys are not provided by Docker/Portainer
IGDB_CLIENT_ID = os.environ.get('IGDB_CLIENT_ID')
IGDB_CLIENT_SECRET = os.environ.get('IGDB_CLIENT_SECRET')
TWITCH_TOKEN_URL = 'https://id.twitch.tv/oauth2/token'

# Immediate check for environment variables
if not IGDB_CLIENT_ID or not IGDB_CLIENT_SECRET:
    print("FATAL ERROR: IGDB_CLIENT_ID and IGDB_CLIENT_SECRET environment variables MUST be set.")
    exit(1)

app = Flask(__name__)
CORS(app) 

# Global token storage
twitch_access_token = {
    'token': None,
    'expires_at': 0 
}

# --- IGDB AUTHENTICATION HANDLER ---

def get_twitch_access_token():
    """Fetches a new Twitch Access Token (for IGDB) if the current one is expired."""
    global twitch_access_token
    
    # Check if the existing token is still valid (60 seconds buffer)
    if twitch_access_token['token'] and twitch_access_token['expires_at'] > time.time() + 60: 
        return twitch_access_token['token']

    # Fetch a new token
    print("Fetching new Twitch access token...")
    auth_params = {
        'client_id': IGDB_CLIENT_ID,
        'client_secret': IGDB_CLIENT_SECRET,
        'grant_type': 'client_credentials'
    }

    try:
        response = requests.post(TWITCH_TOKEN_URL, params=auth_params)
        response.raise_for_status() 
        data = response.json()
        
        if 'access_token' in data:
            twitch_access_token['token'] = data['access_token']
            twitch_access_token['expires_at'] = time.time() + data['expires_in']
            print("Successfully retrieved new token.")
            return twitch_access_token['token']
        else:
            print(f"Auth error: {data}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"Error fetching Twitch token: {e}")
        return None


# --- ROUTES ---

@app.route('/')
def serve_index():
    """Serves the main Syncthing Selective Sync Manager UI."""
    return send_from_directory('.', 'index.html')

@app.route('/api/fetch-game-info', methods=['GET'])
def fetch_game_info():
    """Proxy endpoint to search IGDB for game information."""
    game_title = request.args.get('title')
    if not game_title:
        return jsonify({"error": "Missing 'title' query parameter"}), 400

    token = get_twitch_access_token()
    if not token:
        # 503 Service Unavailable, indicating an external dependency (auth) is failing
        return jsonify({"error": "Failed to authenticate with Twitch/IGDB. Check environment variables."}), 503

    igdb_url = 'https://api.igdb.com/v4/games'

    # Search by title, and get back the name, summary, and cover ID
    search_body = f'search "{game_title}"; fields name, summary, cover; limit 1;'
    
    headers = {
        'Client-ID': IGDB_CLIENT_ID,
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
        'Content-Type': 'text/plain',
    }

    try:
        igdb_response = requests.post(igdb_url, headers=headers, data=search_body)
        igdb_response.raise_for_status()
        
        data = igdb_response.json()

        if not data:
            return jsonify({"title": game_title, "summary": "No detailed game information found.", "coverUrl": "https://placehold.co/64x80/d1d5db/4b5563?text=N%2FA"})

        game = data[0]
        
        # --- Fetch Cover URL based on Cover ID ---
        cover_id = game.get('cover')
        cover_url = 'https://placehold.co/64x80/d1d5db/4b5563?text=No+Cover'

        if cover_id:
            cover_body = f'fields url; where id = {cover_id};'
            cover_response = requests.post('https://api.igdb.com/v4/covers', headers=headers, data=cover_body)
            cover_response.raise_for_status()
            
            cover_data = cover_response.json()
            if cover_data and cover_data[0].get('url'):
                original_url = cover_data[0]['url']
                cover_url = 'https:' + original_url.replace('t_thumb', 't_cover_big')

        # --- Return final structured data ---
        return jsonify({
            "title": game.get('name', 'N/A'),
            "summary": game.get('summary', 'No summary available.'),
            "coverUrl": cover_url
        })

    except requests.exceptions.RequestException as e:
        print(f"IGDB Request Error: {e}")
        return jsonify({"error": f"Failed to fetch from IGDB: {e}"}), 500
    except Exception as e:
        print(f"General Proxy Error: {e}")
        return jsonify({"error": f"An unexpected error occurred: {e}"}), 500

if __name__ == '__main__':
    # Running directly for local testing
    app.run(host='0.0.0.0', port=5000)
