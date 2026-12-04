import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import streamlit as st
from ui.components.layout import theme,sidebar
from ui.services.api_client import call
from ui.views import auth,chat,documents,admin
st.set_page_config(page_title='Knowledge AI',page_icon='◈',layout='wide')
theme()
if not st.session_state.get('token'):
    auth.render(); st.stop()
me=call('GET','/auth/me')
if not me: st.stop()
depts=call('GET','/departments') or []; names={d['id']:d['name'] for d in depts}
chats=call('GET','/chats') or []
sidebar(me,chats)
view=st.session_state.get('view','Chat')
if view=='Conversation history': chat.history(chats,names)
elif view in ('Documents','Upload document','Departments') and me['role'] in ('admin','manager'):
    if view=='Departments': admin.departments(depts)
    else: documents.render(names,view=='Upload document')
elif view=='Users' and me['role']=='admin': admin.users(names)
elif view=='Roles & permissions' and me['role']=='admin': admin.permissions()
else: chat.render(chats,names)
