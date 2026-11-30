# app.py
import streamlit as st
import os
from scripts.harness import AIHarness

# 页面配置
st.set_page_config(page_title="AI Career Graph 架构控制台", page_icon="🧠", layout="wide")
st.title("🧠 AI Career Graph 架构控制台")

harness = AIHarness()

# 侧边栏配置
with st.sidebar:
    st.header("控制面板")
    model_choice = st.radio("选择大模型", ["DeepSeek", "Claude Opus"])
    
    st.divider()
    st.subheader("上下文注入")
    use_nodes = st.checkbox("注入 graph/nodes.yaml")
    
    # 初始化聊天历史
    if st.button("清空对话历史"):
        st.session_state.messages = []
        st.rerun()

# 初始化聊天历史
if "messages" not in st.session_state:
    st.session_state.messages = []

# 展示历史对话
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 聊天输入框
if prompt := st.chat_input("输入你的需求，比如：请帮我设计 Evidence 的数据模型..."):
    # 1. 显示用户输入
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. 准备上下文
    final_prompt = prompt
    if use_nodes and os.path.exists("graph/nodes.yaml"):
        with open("graph/nodes.yaml", "r", encoding="utf-8") as f:
            nodes_content = f.read()
        final_prompt = f"以下是背景参考文件（graph/nodes.yaml）：\n```yaml\n{nodes_content}\n```\n\n【任务】：{prompt}"

    # 3. 调用模型并流式输出
    with st.chat_message("assistant"):
        with st.spinner("思考中..."):
            if model_choice == "DeepSeek":
                response_stream = harness.stream_deepseek(final_prompt)
            else:
                response_stream = harness.stream_claude(final_prompt)
            
            # 流式渲染 Markdown
            response_text = st.write_stream(response_stream)
    
    # 4. 保存 AI 回复到历史
    st.session_state.messages.append({"role": "assistant", "content": response_text})