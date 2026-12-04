import streamlit as st
from ui.services.api_client import call
from ui.components.layout import heading

def departments(depts):
    heading('Departments','Create and manage authorized departments.')
    st.dataframe(depts,use_container_width=True,hide_index=True)
    with st.form('dept'):
        n=st.text_input('Department name'); d=st.text_area('Description'); submit=st.form_submit_button('Create department',type='primary')
    if submit and call('POST','/departments',json={'name':n,'description':d}): st.rerun()

def users(names):
    heading('User management','Manage user roles and department access.')
    users=call('GET','/users') or []
    query=st.text_input('Search users').casefold()
    st.dataframe([u for u in users if query in (u['username']+' '+u.get('email','')).casefold()],hide_index=True,use_container_width=True)
    if not users: return
    uid=st.selectbox('User',[u['id'] for u in users],format_func=lambda i:next(u['username'] for u in users if u['id']==i))
    roles=['employee','manager','admin']; current=next(u['role'] for u in users if u['id']==uid)
    role=st.selectbox('Role',roles,index=roles.index(current),key=f'role_{uid}')
    if st.button('Update role',type='primary') and call('PUT',f'/users/{uid}/role',json={'role':role}): st.rerun()
    st.subheader('Department membership')
    memberships=call('GET',f'/users/{uid}/memberships') or []
    st.write(', '.join(names.get(i,str(i)) for i in memberships) or 'No assigned departments')
    if names:
        dept=st.selectbox('Department',list(names),format_func=names.get)
        a,b=st.columns(2)
        if a.button('Grant access') and call('POST','/memberships',json={'user_id':uid,'dept_id':dept}): st.rerun()
        if b.button('Revoke access') and call('DELETE',f'/memberships/{uid}/{dept}'): st.rerun()

def permissions():
    heading('Roles & permissions','Access rules enforced by FastAPI.')
    st.table([{'Feature':f,'Admin':a,'Manager':m,'Employee':e} for f,a,m,e in [('Own conversations','Yes','Yes','Yes'),('Document Q&A','All','Assigned','Assigned'),('Upload / retry','All','Assigned','No'),('Create departments','Yes','Yes','No'),('Manage roles / membership','Yes','No','No')]])
