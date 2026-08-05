# ============================ STEP 1: IMPORTS ============================
import os

import streamlit as st
from dotenv import load_dotenv

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough

load_dotenv()

# ============================ STEP 2: PAGE CONFIG ============================
st.set_page_config(page_title="Chat With PDF", page_icon="📚", layout="wide")
st.title("RAG Based Chat With PDF 📚")
st.caption("Upload a PDF, ask questions in plain English, get answers grounded only in that document.")

# ============================ STEP 3: SIDEBAR - SETUP ============================
st.sidebar.title("Setup")

api_key = st.sidebar.text_input(
    "Google API Key",
    type="password",
    help="Get a free key at https://aistudio.google.com/app/apikey",
)
if api_key:
    os.environ["GOOGLE_API_KEY"] = api_key
    st.sidebar.success("API key loaded.")
else:
    st.sidebar.info("Paste your Google API key to get started.")

model_name = st.sidebar.selectbox(
    "Gemini model",
    ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"],
    index=0,
)

k_value = st.sidebar.slider("Chunks to retrieve (top-K)", min_value=1, max_value=10, value=4)

uploaded_file = st.sidebar.file_uploader("Upload a PDF", type=["pdf"])

with st.sidebar.expander("What is top-K?"):
    st.write(
        "For every question, the app searches the PDF for the K most "
        "relevant chunks of text and hands only those to the model — "
        "this keeps answers grounded in the document instead of the "
        "model guessing from general knowledge."
    )

# ============================ STEP 4: CACHED LOADERS ============================
@st.cache_resource(show_spinner=False)
def load_embedding_model():
    """The embedding model is heavy and identical across PDFs, so it is
    loaded once per server process rather than once per script rerun."""
    return HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")


@st.cache_resource(show_spinner="Reading and indexing your PDF...")
def build_vectorstore(file_path: str):
    """Rebuilt only when file_path changes (i.e. a new PDF is uploaded),
    since Streamlit's cache key is derived from the function arguments."""
    loader = PyPDFLoader(file_path)
    documents = loader.load()

    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = splitter.split_documents(documents)

    embeddings = load_embedding_model()
    vectorstore = FAISS.from_documents(chunks, embeddings)
    return vectorstore, len(documents), len(chunks)


def format_docs(docs):
    """Join retrieved chunks into a single context block for the prompt."""
    return "\n\n".join(doc.page_content for doc in docs)


# ============================ STEP 5: GATE ON SETUP ============================
if not api_key:
    st.info("Add your Google API key in the sidebar to begin.")
    st.stop()

if not uploaded_file:
    st.info("Upload a PDF in the sidebar to begin.")
    st.stop()

# ============================ STEP 6: SAVE + INDEX THE PDF ============================
SAVE_DIR = "pdf_files"
os.makedirs(SAVE_DIR, exist_ok=True)
file_path = os.path.join(SAVE_DIR, uploaded_file.name)
with open(file_path, "wb") as f:
    f.write(uploaded_file.getbuffer())

vectorstore, num_pages, num_chunks = build_vectorstore(file_path)
st.sidebar.success(f"Indexed {num_pages} page(s) into {num_chunks} chunk(s).")

retriever = vectorstore.as_retriever(search_kwargs={"k": k_value})

# ============================ STEP 7: LCEL RAG CHAIN ============================
llm = ChatGoogleGenerativeAI(model=model_name, temperature=0.2)

prompt = ChatPromptTemplate.from_template(
    """Answer the question using ONLY the context below.
If the answer isn't in the context, say "I don't know based on the document."

Context:
{context}

Question: {question}
"""
)

rag_chain = (
    {"context": retriever | format_docs, "question": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

# ============================ STEP 8: CHAT UI ============================
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

for role, message in st.session_state.chat_history:
    with st.chat_message(role):
        st.markdown(message)

user_question = st.chat_input("Ask a question about the PDF...")

if user_question:
    st.session_state.chat_history.append(("user", user_question))
    with st.chat_message("user"):
        st.markdown(user_question)

    with st.chat_message("assistant"):
        response = st.write_stream(rag_chain.stream(user_question))

    st.session_state.chat_history.append(("assistant", response))
