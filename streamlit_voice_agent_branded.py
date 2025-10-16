import os
import sys
import signal
import threading
import time
import dotenv
import streamlit as st
from datetime import datetime
from queue import Queue

from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation
from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

# Load environment variables
dotenv.load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Voice Agent",
    page_icon="🎤",
    layout="wide"
)

# Custom CSS for better UI
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        text-align: center;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .status-running {
        color: #28a745;
        font-weight: bold;
    }
    .status-stopped {
        color: #dc3545;
        font-weight: bold;
    }
    .chat-message {
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .user-message {
        background-color: #e3f2fd;
        border-left: 4px solid #2196f3;
    }
    .agent-message {
        background-color: #f3e5f5;
        border-left: 4px solid #9c27b0;
    }
    .timestamp {
        font-size: 0.8rem;
        color: #666;
    }
    .logo-container {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 2rem;
        padding: 2rem 0;
    }
    .logo-divider {
        width: 80%;
        height: 2px;
        background: linear-gradient(90deg, transparent, #ddd, transparent);
        margin: 1rem auto;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'conversation' not in st.session_state:
    st.session_state.conversation = None
if 'is_running' not in st.session_state:
    st.session_state.is_running = False
if 'messages' not in st.session_state:
    st.session_state.messages = []
if 'conversation_id' not in st.session_state:
    st.session_state.conversation_id = None
if 'stop_requested' not in st.session_state:
    st.session_state.stop_requested = False
if 'conversation_thread' not in st.session_state:
    st.session_state.conversation_thread = None
if 'thread_started' not in st.session_state:
    st.session_state.thread_started = False
if 'message_queue' not in st.session_state:
    st.session_state.message_queue = Queue()
if 'error_message' not in st.session_state:
    st.session_state.error_message = None

# Get credentials
agent_id = os.getenv("AGENT_ID")
api_key = os.getenv("ELEVENLABS_API_KEY")

# UI Header
st.markdown('<div class="main-header">🎤 Voice Agent Interface</div>', unsafe_allow_html=True)

# Sidebar with logos
with st.sidebar:
    st.markdown('<div class="logo-container">', unsafe_allow_html=True)
    
    # Honda Logo
    honda_logo_path = "honda_logo.jpg"
    if os.path.exists(honda_logo_path):
        st.image(honda_logo_path, width='stretch')
    else:
        st.markdown("""
        <div style="background-color: #000; padding: 2rem; border-radius: 10px; text-align: center;">
            <h1 style="color: white; margin: 0; font-family: Arial, sans-serif; font-weight: bold;">HONDA</h1>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown('<div class="logo-divider"></div>', unsafe_allow_html=True)
    
    # IBM Logo
    ibm_logo_path = "ibm_logo.png"
    if os.path.exists(ibm_logo_path):
        st.image(ibm_logo_path, width='stretch')
    else:
        st.markdown("""
        <div style="background: linear-gradient(135deg, #0f62fe 0%, #0043ce 100%); padding: 2rem; border-radius: 10px; text-align: center;">
            <h1 style="color: white; margin: 0; font-family: 'IBM Plex Sans', Arial, sans-serif; font-weight: bold; letter-spacing: 0.2em;">IBM</h1>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown('</div>', unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Session Info
    st.header("📊 Session Info")
    
    if st.session_state.conversation_id:
        st.success(f"**Conversation ID:**\n{st.session_state.conversation_id}")
    
    total_messages = len(st.session_state.messages)
    user_messages = len([m for m in st.session_state.messages if m['role'] == 'user'])
    agent_messages = len([m for m in st.session_state.messages if m['role'] == 'agent'])
    
    st.metric("Total Messages", total_messages)
    col1, col2 = st.columns(2)
    col1.metric("User", user_messages)
    col2.metric("Agent", agent_messages)
    
    st.markdown("---")
    
    # Instructions
    st.header("ℹ️ Instructions")
    st.markdown("""
    1. Click **Start Conversation** to begin
    2. Speak naturally to the agent
    3. Your speech and agent responses will appear in real-time
    4. Click **Stop Conversation** to end
    """)

# Main content area
col1, col2, col3 = st.columns([1, 2, 1])

with col2:
    if not st.session_state.is_running:
        if st.button("🎤 Start Conversation", type="primary", width='stretch'):
            st.session_state.stop_requested = False
            st.session_state.messages = []
            st.session_state.is_running = True
            st.rerun()
    else:
        if st.button("🛑 Stop Conversation", type="secondary", width='stretch'):
            st.session_state.stop_requested = True
            st.rerun()

# Status indicator
if st.session_state.is_running:
    st.markdown('<p class="status-running">🟢 Status: Active - Listening...</p>', unsafe_allow_html=True)
else:
    st.markdown('<p class="status-stopped">🔴 Status: Inactive</p>', unsafe_allow_html=True)

st.markdown("---")

# Chat display area
st.subheader("💬 Conversation")

# Placeholder for messages
message_container = st.container()

# Display messages
with message_container:
    if st.session_state.messages:
        for msg in st.session_state.messages:
            if msg['role'] == 'user':
                st.markdown(f"""
                <div class="chat-message user-message">
                    <strong>👤 You</strong> <span class="timestamp">{msg['timestamp']}</span><br>
                    {msg['content']}
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class="chat-message agent-message">
                    <strong>🤖 Honda </strong> <span class="timestamp">{msg['timestamp']}</span><br>
                    {msg['content']}
                </div>
                """, unsafe_allow_html=True)
    else:
        st.info("No messages yet. Start a conversation to see the transcription here.")

# Conversation management
class ConversationManager:
    """Manages the conversation in a separate thread"""
    def __init__(self, message_queue):
        self.message_queue = message_queue
        self.conversation = None
        self.conversation_id = None
        self.error = None
    
    def add_user_message(self, transcript):
        """Callback when user speaks - thread-safe"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = {
            'role': 'user',
            'content': transcript,
            'timestamp': timestamp
        }
        self.message_queue.put(message)

    def add_agent_message(self, response):
        """Callback when agent responds - thread-safe"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = {
            'role': 'agent',
            'content': response,
            'timestamp': timestamp
        }
        self.message_queue.put(message)

    def add_agent_correction(self, original, corrected):
        """Callback when agent corrects itself - thread-safe"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        message = {
            'role': 'agent',
            'content': f"~~{original}~~ → {corrected}",
            'timestamp': timestamp
        }
        self.message_queue.put(message)
        
    def run(self):
        """Run the voice conversation"""
        try:
            elevenlabs = ElevenLabs(api_key=api_key)
            
            self.conversation = Conversation(
                elevenlabs,
                agent_id,
                requires_auth=bool(api_key),
                audio_interface=DefaultAudioInterface(),
                callback_agent_response=self.add_agent_message,
                callback_agent_response_correction=self.add_agent_correction,
                callback_user_transcript=self.add_user_message,
            )
            
            self.conversation.start_session()
            
            # Wait for session to end
            self.conversation_id = self.conversation.wait_for_session_end()
            
        except Exception as e:
            self.error = str(e)
            self.message_queue.put({
                'role': 'system',
                'content': f"Error: {str(e)}",
                'timestamp': datetime.now().strftime("%H:%M:%S")
            })
    
    def stop(self):
        """Stop the conversation"""
        if self.conversation:
            try:
                self.conversation.end_session()
            except Exception as e:
                self.error = str(e)

# Process messages from queue
while not st.session_state.message_queue.empty():
    msg = st.session_state.message_queue.get()
    st.session_state.messages.append(msg)

# Handle conversation lifecycle
if st.session_state.is_running and not st.session_state.thread_started:
    # Start the conversation thread only once
    st.session_state.thread_started = True
    manager = ConversationManager(st.session_state.message_queue)
    st.session_state.conversation = manager
    thread = threading.Thread(target=manager.run, daemon=True)
    st.session_state.conversation_thread = thread
    thread.start()

elif st.session_state.stop_requested:
    # Stop the conversation
    if st.session_state.conversation:
        st.session_state.conversation.stop()
    
    st.session_state.conversation = None
    st.session_state.is_running = False
    st.session_state.thread_started = False
    st.session_state.conversation_thread = None
    st.session_state.stop_requested = False
    st.success("Conversation stopped successfully!")
    time.sleep(1)
    st.rerun()

# Check if conversation ended naturally
if st.session_state.conversation and hasattr(st.session_state.conversation, 'conversation_id'):
    if st.session_state.conversation.conversation_id and not st.session_state.conversation_id:
        st.session_state.conversation_id = st.session_state.conversation.conversation_id
        st.session_state.is_running = False
        st.session_state.thread_started = False

# Display error if any
if st.session_state.conversation and hasattr(st.session_state.conversation, 'error'):
    if st.session_state.conversation.error and not st.session_state.error_message:
        st.session_state.error_message = st.session_state.conversation.error
        st.error(f"Error: {st.session_state.error_message}")

# Auto-refresh to show new messages
if st.session_state.is_running:
    time.sleep(0.5)
    st.rerun()
