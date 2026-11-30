# web_console.py
import streamlit as st
import os
import sys

# 确保能引用 scripts 目录下的 harness
sys.path.append(os.path.join(os.path.dirname(__file__), "scripts"))
from harness import AIHarness

st.set_page_config(page_title="AI Career Graph 控制台", page_icon="🧠", layout="wide")
st.title("🧠 AI Career Graph 架构控制台")

harness = AIHarness()

# 侧边栏
with st.sidebar:
    st.header("控制面板")
    model_choice = st.radio("选择大模型", ["DeepSeek", "Claude Opus 5.5"])
    st.divider()
    if st.button("清空对话历史"):
        st.session_state.messages = []
        st.rerun()

# 初始化历史
if "messages" not in st.session_state:
    st.session_state.messages = []

# 显示历史
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 用户输入
if prompt := st.chat_input("输入你的需求，比如：请帮我写一份关于 RAG 架构的文档..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("思考中..."):
            try:
                # 流式调用
                if model_choice == "DeepSeek":
                    response_stream = harness.stream_deepseek(prompt)
                else:
                    response_stream = harness.stream_claude(prompt)
                
                response_text = st.write_stream(response_stream)
                st.session_state.messages.append({"role": "assistant", "content": response_text})
            except Exception as e:
                st.error(f"调用失败: {e}")