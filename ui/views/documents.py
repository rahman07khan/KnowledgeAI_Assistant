import streamlit as st
from ui.services.api_client import call
from ui.components.layout import heading,navigate

def render(names,upload=False):
    heading('Upload document' if upload else 'Documents','Add knowledge to your department' if upload else 'Manage documents and monitor processing status.')
    if not names: st.info('No authorized departments.'); return
    dept=st.selectbox('Department',list(names),format_func=names.get)
    if upload:
        with st.container(border=True):
            f=st.file_uploader('Drag and drop a PDF or TXT file',type=['pdf','txt']); st.caption('Maximum size: 20 MB')
            if st.button('Upload & process',type='primary',disabled=f is None):
                if f.size>20*1024*1024: st.error('File exceeds 20 MB.'); return
                r=call('POST','/documents/upload',data={'dept_id':dept},files={'file':(f.name,f.getvalue(),f.type)})
                if r: st.success(f"Document submitted. Status: {r['status']}")
        return
    if st.button('＋ Upload document',type='primary'): navigate('Upload document')
    docs=call('GET',f'/documents?dept_id={dept}') or []
    for col,status in zip(st.columns(4),['completed','pending','processing','failed']): col.metric(status.title(),sum(d['status']==status for d in docs))
    a,b=st.columns(2); query=a.text_input('Search documents').casefold(); status=b.selectbox('Status',['All','completed','pending','processing','failed'])
    st.button('Refresh status')
    for d in docs:
        if query not in d['file_name'].casefold() or status!='All' and d['status']!=status: continue
        with st.container(border=True):
            a,b,c=st.columns([4,2,1]); a.write(d['file_name']); a.caption(str(d.get('created_at',''))); b.write({'completed':'🟢 Completed','pending':'🟡 Pending','processing':'🔵 Processing','failed':'🔴 Failed'}.get(d['status'],d['status']))
            if d['status'] in ('failed','pending') and c.button('Retry',key=f"retry_{d['id']}"):
                if call('POST',f"/documents/{d['id']}/retry"): st.success('Queued for processing')
            if d.get('error_message'): st.caption(d['error_message'])
