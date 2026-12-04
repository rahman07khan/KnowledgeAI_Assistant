import os
import requests
import streamlit as st
from dotenv import load_dotenv
load_dotenv()
BASE = os.getenv('API_URL', 'http://localhost:8000').rstrip('/')

def call(method, path, **kwargs):
    try:
        response = requests.request(method, BASE + path, headers={'Authorization': 'Bearer ' + st.session_state.get('token', '')}, timeout=120, **kwargs)
        if response.status_code == 401 and st.session_state.get('token'):
            st.session_state.clear()
            st.rerun()
        if not response.ok:
            try: detail = response.json().get('detail', response.text)
            except ValueError: detail = response.text
            st.error(str(detail))
            return None
        return response.json()
    except requests.RequestException:
        st.error('Cannot connect to the backend. Check FastAPI and API_URL.')
        return None
