"""Web interface. Run with: streamlit run app.py"""
import uuid

import streamlit as st

import config
import ingest
import pipeline
import store

st.set_page_config(page_title=config.APP_NAME, page_icon="📚")
st.session_state.setdefault("conversation", str(uuid.uuid4()))
st.session_state.setdefault("chat", [])

st.sidebar.title(config.APP_NAME)
page = st.sidebar.radio("Menu", ["Chat", "Documents", "Approvals", "Metrics"])
st.sidebar.caption(f"Mode: {config.MODE} · Built by {config.OWNER_NAME}")
if st.sidebar.button("New conversation"):
    st.session_state.conversation = str(uuid.uuid4())
    st.session_state.chat = []

st.header(page)

if page == "Chat":
    for item in st.session_state.chat:
        with st.chat_message("user"):
            st.text(item["question"])
        with st.chat_message("assistant"):
            st.text(item["answer"])  # st.text: never render document content as HTML
            for number, source in enumerate(item["sources"], 1):
                with st.expander(f"[{number}] {source['title']} · page {source['page']}"):
                    st.text(source["text"])
    if st.session_state.chat:
        up, down = st.columns(2)
        clicked = 1 if up.button("👍 Helpful") else -1 if down.button("👎 Not helpful") else 0
        if clicked:
            store.execute("INSERT INTO feedback(rating, question) VALUES (?, ?)",
                          (clicked, st.session_state.chat[-1]["question"]))
            st.toast("Feedback saved")
    question = st.chat_input("Ask about your documents")
    if question:
        try:
            result = pipeline.ask(question[:2000], st.session_state.conversation)
            st.session_state.chat.append({"question": question, **result})
            st.rerun()
        except Exception as error:
            st.error(f"Could not answer: {error}")

elif page == "Documents":
    with st.form("upload", clear_on_submit=True):
        file = st.file_uploader("Add a document", type=["pdf", "docx", "txt", "md"])
        if st.form_submit_button("Upload") and file:
            try:
                st.success(f"Indexed {ingest.ingest(file.name, file.getvalue())} chunks")
            except Exception as error:
                st.error(f"Upload failed: {error}")
    for doc in store.query("SELECT * FROM documents ORDER BY id DESC"):
        left, right = st.columns([4, 1])
        left.text(f"{doc['title']}  ({doc['created_at']})")
        if right.button("Delete", key=f"del{doc['id']}"):
            st.toast("Sent for approval" if store.request_delete(doc["id"]) else "Already pending")

elif page == "Approvals":
    pending = store.query("SELECT * FROM approvals WHERE status='pending'")
    if not pending:
        st.info("Nothing waiting for review.")
    for item in pending:
        st.text(f"Delete: {item['title']}")
        yes, no = st.columns(2)
        if yes.button("Approve", key=f"yes{item['id']}"):
            store.decide(item["id"], True)
            st.rerun()
        if no.button("Reject", key=f"no{item['id']}"):
            store.decide(item["id"], False)
            st.rerun()

else:
    a, b, c = st.columns(3)
    a.metric("Documents", store.query("SELECT count(*) n FROM documents")[0]["n"])
    b.metric("Helpful", store.query("SELECT count(*) n FROM feedback WHERE rating=1")[0]["n"])
    c.metric("Not helpful", store.query("SELECT count(*) n FROM feedback WHERE rating=-1")[0]["n"])
    st.subheader("Recent activity")
    st.dataframe(store.query("SELECT created_at, action, detail FROM audit "
                             "ORDER BY id DESC LIMIT 50"))
