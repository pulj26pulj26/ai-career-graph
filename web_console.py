# web_console.py
import streamlit as st
import os
import sys
import json

# 确保能引用 scripts 目录下的模块
sys.path.append(os.path.join(os.path.dirname(__file__), "scripts"))
from harness import AIHarness
from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine

st.set_page_config(page_title="AI Career Graph 控制台", page_icon="🧠", layout="wide")
st.title("🧠 AI Career Graph 架构控制台")

harness = AIHarness()
checker = EvidenceChecker()
engine = OntologyRuleEngine()

# 侧边栏
with st.sidebar:
    st.header("控制面板")
    model_choice = st.radio("选择大模型进行对话", ["DeepSeek", "Claude Opus 5.5"])
    st.divider()
    if st.button("清空对话历史"):
        st.session_state.messages = []
        st.rerun()

# 分页：对话 vs 审查
tab1, tab2 = st.tabs(["💬 模型对话", "🛡️ 节点证据审查 (Evidence Gate)"])

# ================= Tab 1: 对话 =================
with tab1:
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("输入你的需求，比如：请帮我写一份关于 RAG 架构的文档..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("思考中..."):
                try:
                    if model_choice == "DeepSeek":
                        response_stream = harness.stream_deepseek(prompt)
                    else:
                        response_stream = harness.stream_claude(prompt)
                    
                    response_text = st.write_stream(response_stream)
                    st.session_state.messages.append({"role": "assistant", "content": response_text})
                except Exception as e:
                    st.error(f"调用失败: {e}")

# ================= Tab 2: 证据审查 =================
with tab2:
    st.markdown("### 🎯 提交代码与证据，申请通关节点")
    col1, col2 = st.columns([1, 2])
    
    with col1:
        node_id = st.selectbox("选择要挑战的节点", ["A2", "A1", "S1", "A3"])
        st.info("A2 节点要求：设计组件级评估，识别失败模式，记录约束变化。")
        
        # 一键加载示例的作弊按钮（方便演示）
        if st.button("📥 一键加载示例证据 (A1)"):
            try:
                with open("scripts/agent_workflow.py", "r", encoding="utf-8") as f:
                    st.session_state["code_input"] = f.read()
                with open("docs/evidence/a1_trace_log.txt", "r", encoding="utf-8") as f:
                    st.session_state["trace_input"] = f.read()
                st.success("示例证据加载成功！")
            except Exception as e:
                st.error(f"加载失败: {e}")

    with col2:
        code_input = st.text_area("1. 粘贴核心代码", value=st.session_state.get("code_input", ""), height=250)
        trace_input = st.text_area("2. 粘贴运行日志/Trace", value=st.session_state.get("trace_input", ""), height=150)

    if st.button("🚀 提交审查 (Run Pipeline)", type="primary"):
        if not code_input:
            st.warning("请先粘贴代码！")
        else:
            st.divider()
            st.subheader("⏳ 审查流程")
            
            # 拼装大礼包
            submission = f"### 1. 核心代码\n```python\n{code_input}\n```\n\n### 2. 运行轨迹日志\n```text\n{trace_input}\n```"
            
            with st.status("正在调用 AI 审查器 (DeepSeek)...", expanded=True) as status:
                review_result = checker.review_evidence(node_id, submission)
                ai_status = review_result.get("status")
                st.write(f"AI 审查结论: **{ai_status}**")
                st.write(f"AI 审查意见: {review_result.get('reason')}")
                if ai_status != "verified" and review_result.get("missing_signals"):
                    st.write(f"❌ 缺失信号: {review_result.get('missing_signals')}")
                status.update(label="AI 审查完成", state="complete", expanded=False)
            
            with st.status("正在通过本体规则引擎 (Ontology Gate)...", expanded=True) as status:
                active_nodes = ["S2"]
                can_activate, msg = engine.check_parallel_limit(active_nodes, node_id)
                st.write(f"并行限制检查: {msg}")
                
                required_status = engine.rules.get("evidence_gate", {}).get("required_status_for_unlock", "verified")
                
                if ai_status != required_status:
                    st.error(f"⛔ 证据门禁拒绝：解锁 {node_id} 需要 {required_status} 证据，但 AI 审查结果为 {ai_status}。")
                    status.update(label="规则门禁拦截", state="error", expanded=False)
                else:
                    st.success(f"✅ 证据门禁通过，节点 {node_id} 成功解锁！")
                    status.update(label="通关成功", state="complete", expanded=False)
                    st.balloons()