import streamlit as st
from ui.services.api_client import call
from ui.components.layout import heading,navigate

def render(chats,names):
    heading('AI Knowledge Assistant','Ask questions about your organization’s documents or start a general AI conversation.')
    current=next((c for c in chats if c['id']==st.session_state.get('chat')),None)
    if not current:
        with st.container(border=True):
            st.subheader('How can I help you today?')
            mode=st.radio('Mode',['rag','general'],format_func=lambda x:'Document Q&A' if x=='rag' else 'General AI Chat',horizontal=True)
            dept=st.selectbox('Department',list(names),format_func=names.get) if mode=='rag' and names else None
            title=st.text_input('Conversation title','New chat')
            if mode=='rag' and not names: st.info('Ask your administrator for department access.')
            if st.button('Start conversation',type='primary',disabled=mode=='rag' and dept is None):
                r=call('POST','/chats',json={'title':title,'mode':mode,'dept_id':dept})
                if r: st.session_state.chat=r['id']; st.rerun()
        return
    st.subheader(current['title']); st.caption(('Document Q&A · '+names.get(current['dept_id'],'Restricted department')) if current['mode']=='rag' else 'General AI Chat · Gemini')
    messages=call('GET',f"/chats/{current['id']}/messages")
    if messages is None: return
    for m in messages:
        with st.chat_message('user'): st.write(m['question'])
        with st.chat_message('assistant'):
            st.markdown(m['response']); st.caption(str(m.get('created_at','')))
            if m['sources']:
                with st.expander(f"Sources ({len(m['sources'])})",expanded=True):
                    for source in m['sources']:
                        with st.container(border=True):
                            st.write(f"[{source['id']}] {source['file']}"); st.caption(f"Page {source.get('page') or 'N/A'} · Similarity {source.get('score','N/A')}")
    if q:=st.chat_input('Ask a question…',max_chars=8000):
        with st.spinner('Generating response…'):
            if call('POST',f"/chats/{current['id']}/messages",json={'question':q}): st.rerun()

def history(chats,names):
    heading('Conversation history','Find and reopen your previous conversations.')
    query=st.text_input('Search conversations').casefold()
    for c in chats:
        if query not in c['title'].casefold(): continue
        with st.container(border=True):
            a,b=st.columns([4,1]); a.write(c['title']); a.caption(f"{c['mode'].upper()} · {names.get(c['dept_id'],'—')} · {c.get('created_at','')}")
            if b.button('Open',key=f"open_{c['id']}"): st.session_state.chat=c['id']; navigate('Chat')
