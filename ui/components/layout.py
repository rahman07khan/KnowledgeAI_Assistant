from pathlib import Path
import streamlit as st

def theme():
    st.markdown('<style>'+ (Path(__file__).parents[1]/'assets/styles.css').read_text()+'</style>', unsafe_allow_html=True)

def heading(title, subtitle):
    st.title(title)
    st.caption(subtitle)

def navigate(page):
    st.session_state.view = page
    st.rerun()

def sidebar(me, chats):
    with st.sidebar:
        st.markdown('## ◈ Knowledge AI')
        st.caption('Enterprise AI Knowledge Assistant · V2.1')
        if st.button('＋ New chat', type='primary', use_container_width=True):
            st.session_state.pop('chat',None); navigate('Chat')
        pages=['Chat','Conversation history']
        if me['role'] in ('admin','manager'): pages += ['Documents','Upload document','Departments']
        if me['role']=='admin': pages += ['Users','Roles & permissions']
        for page in pages:
            if st.button(page, key='nav_'+page, use_container_width=True, type='primary' if st.session_state.get('view','Chat')==page else 'secondary'): navigate(page)
        st.divider(); st.caption('RECENT CONVERSATIONS')
        for c in chats[:8]:
            if st.button(c['title'],key=f"recent_{c['id']}",use_container_width=True):
                st.session_state.chat=c['id']; navigate('Chat')
        st.divider(); st.write(me['username']); st.caption(me['role'].title())
        if st.button('Sign out',use_container_width=True): st.session_state.clear(); st.rerun()
