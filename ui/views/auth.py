import streamlit as st
from ui.services.api_client import call

def render():
    left,right=st.columns([1,1],gap='large')
    with left:
        st.markdown('## ◈ Knowledge AI')
        st.title('Your organization’s knowledge, at your fingertips.')
        st.write('Search internal documents, get source-backed answers and start AI conversations.')
        st.info('Department-level access · Secure sign-in · Persistent conversations')
    with right:
        with st.container(border=True):
            login,register=st.tabs(['Sign in','Create account'])
            with login:
                st.subheader('Welcome back')
                with st.form('login'):
                    u=st.text_input('Username'); p=st.text_input('Password',type='password'); submit=st.form_submit_button('Sign in',type='primary',use_container_width=True)
                if submit:
                    r=call('POST','/auth/login',json={'username':u,'password':p})
                    if r: st.session_state.token=r['access_token']; st.rerun()
            with register:
                st.subheader('Create employee account')
                with st.form('signup'):
                    u=st.text_input('Username'); e=st.text_input('Work email'); p=st.text_input('Password',type='password'); confirm=st.text_input('Confirm password',type='password'); submit=st.form_submit_button('Register',type='primary',use_container_width=True)
                if submit:
                    if p!=confirm or len(p)<10 or '@' not in e: st.error('Enter a valid email and matching passwords of at least 10 characters.')
                    elif call('POST','/auth/signup',json={'username':u,'email':e,'password':p}): st.success('Account created. Sign in; an administrator can assign department access.')
