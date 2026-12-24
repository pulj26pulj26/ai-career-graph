# web_console.py
import streamlit as st
import os
import sys
import json
import datetime
import re
import plotly.graph_objects as go

# 确保能引用 scripts 目录下的模块
sys.path.append(os.path.join(os.path.dirname(__file__), "scripts"))
from harness import AIHarness
from evidence_checker import EvidenceChecker
from rule_engine import OntologyRuleEngine

st.set_page_config(page_title="AI Career Graph 控制台", page_icon="🧠", layout="wide")

# --- 会话持久化辅助函数 ---
SESSION_DIR = "data/sessions"
os.makedirs(SESSION_DIR, exist_ok=True)

def get_sessions():
    files = [f for f in os.listdir(SESSION_DIR) if f.endswith(".json")]
    return sorted(files, reverse=True)

def load_session(filename):
    filepath = os.path.join(SESSION_DIR, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def save_session(messages, filename):
    filepath = os.path.join(SESSION_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)

# 初始化界面
st.title("🧠 AI Career Graph 架构控制台")

harness = AIHarness()
checker = EvidenceChecker()
engine = OntologyRuleEngine()

# 激活状态只属于当前控制台会话，初始为空，不再伪造固定节点。
if "active_nodes" not in st.session_state:
    st.session_state.active_nodes = []

# ================= 侧边栏 =================
with st.sidebar:
    st.header("控制面板")

    # --- 历史会话管理 ---
    st.subheader("📂 历史会话")
    sessions = get_sessions()

    if st.button("➕ 新建对话", width="stretch"):
        # 初始叫“新对话_日期”
        new_id = f"新对话_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        st.session_state.current_session_id = new_id
        st.session_state.messages = []
        save_session([], new_id)
        st.rerun()

    if sessions:
        if "current_session_id" not in st.session_state or st.session_state.current_session_id not in sessions:
            st.session_state.current_session_id = sessions[0]
            st.session_state.messages = load_session(sessions[0])

        selected_session = st.selectbox(
            "选择历史记录",
            options=sessions,
            index=sessions.index(st.session_state.current_session_id)
        )

        if selected_session != st.session_state.current_session_id:
            st.session_state.current_session_id = selected_session
            st.session_state.messages = load_session(selected_session)
            st.rerun()
    else:
        if "current_session_id" not in st.session_state:
            new_id = f"新对话_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            st.session_state.current_session_id = new_id
            st.session_state.messages = []
            save_session([], new_id)

    st.divider()

    # 开关配置
    force_context = st.checkbox("💉 强制注入项目上下文", value=False, help="勾选后，每次对话都会强制携带 PROJECT_CONTEXT.md 的背景信息")
    model_choice = st.radio("选择大模型进行对话", ["DeepSeek", "Claude Opus 5.5"])

    if st.button("🗑️ 删除当前会话"):
        filepath = os.path.join(SESSION_DIR, st.session_state.current_session_id)
        if os.path.exists(filepath):
            os.remove(filepath)
        if "current_session_id" in st.session_state:
            del st.session_state.current_session_id
        st.rerun()

# ================= 主区域分页 =================
tab1, tab2 = st.tabs(["💬 模型对话", "🛡️ 节点证据审查 (Evidence Gate)"])

# ================= Tab 1: 对话 =================
with tab1:
    # 1. 渲染历史消息
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 2. 处理用户新输入
    if prompt := st.chat_input("输入你的需求..."):

        # 【核心逻辑】：如果是新对话的第一条消息，自动重命名文件
        if len(st.session_state.messages) == 0:
            # (1) 过滤掉不能做文件名的特殊字符
            clean_prompt = re.sub(r'[\\/:*?"<>|]', '', prompt).strip()
            # (2) 截取前 10 个字作为主题
            topic = clean_prompt[:10] + ("..." if len(clean_prompt) > 10 else "")
            if not topic: # 防止用户只输入了特殊符号
                topic = "无主题"

            date_str = datetime.datetime.now().strftime('%Y%m%d')
            new_id = f"{topic}_{date_str}.json"
            new_filepath = os.path.join(SESSION_DIR, new_id)
            old_filepath = os.path.join(SESSION_DIR, st.session_state.current_session_id)

            # (3) 防止同名冲突
            counter = 1
            while os.path.exists(new_filepath) and new_filepath != old_filepath:
                new_id = f"{topic}_{date_str}_{counter}.json"
                new_filepath = os.path.join(SESSION_DIR, new_id)
                counter += 1

            # (4) 执行重命名
            if os.path.exists(old_filepath):
                os.rename(old_filepath, new_filepath)

            # 更新当前 session_id
            st.session_state.current_session_id = new_id

        # (5) 追加并渲染用户消息
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 保存历史记录
        save_session(st.session_state.messages, st.session_state.current_session_id)

        # (6) 请求大模型并渲染 AI 回复
        with st.chat_message("assistant"):
            with st.spinner("思考中..."):
                try:
                    # 如果勾选了强制注入，给 prompt 加上隐藏的触发词
                    actual_prompt = prompt
                    if force_context:
                        actual_prompt = f"[项目上下文] {prompt}"

                    if model_choice == "DeepSeek":
                        response_stream = harness.stream_deepseek(actual_prompt)
                    else:
                        response_stream = harness.stream_claude(actual_prompt)

                    # 流式渲染
                    response_text = st.write_stream(response_stream)

                    # (7) 追加 AI 回复并保存
                    st.session_state.messages.append({"role": "assistant", "content": response_text})
                    save_session(st.session_state.messages, st.session_state.current_session_id)
                except Exception as e:
                    st.error(f"调用失败: {e}")

# ================= Tab 2: 证据审查 =================
with tab2:
    st.markdown("### 🎯 提交代码与证据，申请通关节点")
    active_labels = ", ".join(st.session_state.active_nodes) or "无"
    st.caption(f"当前会话已激活节点：{active_labels}")
    col1, col2 = st.columns([1, 2])

    with col1:
        all_node_ids = [n["id"] for n in engine.nodes]
        node_id = st.selectbox("选择要挑战的节点", all_node_ids)
        st.info(f"当前挑战节点：{node_id}。请在下方提交真实的代码与可复现的运行日志（需包含统计学/工程学证据）。")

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
        commit_msg = st.text_area(
            "3. 本次提交的 commit message（写清'为什么选 X 而不是 Y'）",
            value=st.session_state.get("commit_msg", ""),
            height=100,
            placeholder="例如: feat: 选用 fallback 降级而非重试 —— 主模型超时成本高于切换成本",
        )

    if st.button("🚀 提交审查 (Run Pipeline)", type="primary"):
        if not code_input:
            st.warning("请先粘贴代码！")
        else:
            if not commit_msg.strip():
                st.info("💡 建议补上 commit message，否则审查器会因缺'决策记录'判 warn。")
            st.divider()
            st.subheader("⏳ 审查流程")

            submission = (
                f"### 1. 核心代码\n```python\n{code_input}\n```\n\n"
                f"### 2. 运行轨迹日志\n```text\n{trace_input}\n```\n\n"
                f"### 3. Commit Message\n```text\n{commit_msg or '(未提供)'}\n```"
            )
            review_completed = False
            current_vector = {}
            with st.status("正在调用 AI 审查器 (DeepSeek)...", expanded=True) as review_status:
                try:
                    review_result = checker.review_evidence(node_id, submission)
                    if not isinstance(review_result, dict):
                        raise ValueError("审查器必须返回字典，不能解锁节点。")

                    ai_status = review_result.get("status")
                    st.write(f"AI 审查结论: **{ai_status}**")
                    st.write(f"AI 审查意见: {review_result.get('reason', '未提供')}")
                    if ai_status != "verified" and review_result.get("missing_signals"):
                        st.write(f"缺失信号: {review_result.get('missing_signals')}")

                    # 经验矢量统一使用 0—5 分；非法数值直接拦截，不参与解锁。
                    current_vector = engine.validate_experience_vector(
                        review_result.get("experience_vector", {})
                    )
                    target_req_dict = engine.validate_experience_vector(
                        engine.get_node_requirements(node_id)
                    )
                    dimensions = engine.VECTOR_DIMENSIONS
                    current_scores = [current_vector[dimension] for dimension in dimensions]
                    target_scores = [target_req_dict[dimension] for dimension in dimensions]

                    categories = [
                        "复杂度 (Complexity)",
                        "规模 (Scale)",
                        "不确定性 (Uncertainty)",
                        "自主性 (Autonomy)",
                        "证据强度 (Evidence)",
                    ]
                    categories_closed = categories + [categories[0]]
                    current_closed = current_scores + [current_scores[0]]
                    target_closed = target_scores + [target_scores[0]]

                    fig = go.Figure()
                    fig.add_trace(go.Scatterpolar(
                        r=current_closed,
                        theta=categories_closed,
                        fill="toself",
                        name="当前经验矢量（AI 评估，0—5 分）",
                        fillcolor="rgba(31, 119, 180, 0.3)",
                        line=dict(color="rgb(31, 119, 180)"),
                    ))
                    fig.add_trace(go.Scatterpolar(
                        r=target_closed,
                        theta=categories_closed,
                        fill="toself",
                        name=f"目标要求 ({node_id})",
                        fillcolor="rgba(255, 127, 14, 0.1)",
                        line=dict(color="rgb(255, 127, 14)", dash="dash"),
                    ))
                    fig.update_layout(
                        polar=dict(
                            radialaxis=dict(
                                visible=True,
                                range=[
                                    engine.VECTOR_MIN_SCORE,
                                    engine.VECTOR_MAX_SCORE,
                                ],
                            )
                        ),
                        showlegend=True,
                        margin=dict(l=40, r=40, t=40, b=40),
                        height=400,
                    )
                    st.plotly_chart(fig, width="stretch")

                    gap_messages = []
                    overflow_messages = []
                    for category, target, current in zip(
                        categories, target_scores, current_scores
                    ):
                        difference = target - current
                        name = category.split(" ")[0]
                        if difference > 0:
                            gap_messages.append(f"{name}: 缺 {difference:.2f}")
                        elif difference < 0:
                            overflow_messages.append(f"{name}: 溢出 {-difference:.2f}")

                    if gap_messages:
                        st.warning("能力缺口：" + " | ".join(gap_messages))
                    if overflow_messages:
                        st.info("超出目标：" + " | ".join(overflow_messages))
                    if not gap_messages and not overflow_messages:
                        st.success("各维度符合目标要求。")

                    review_completed = True
                    review_status.update(
                        label="AI 审查与经验矢量校验完成",
                        state="complete",
                        expanded=False,
                    )
                except Exception as exc:
                    st.error(f"审查或经验矢量校验失败，未解锁节点：{exc}")
                    review_status.update(
                        label="审查失败",
                        state="error",
                        expanded=True,
                    )

            if review_completed:
                with st.status("正在通过本体规则引擎 (Ontology Gate)...", expanded=True) as gate_status:
                    prerequisite_warnings = engine.check_prerequisite_warning(node_id)
                    if prerequisite_warnings:
                        for warning in prerequisite_warnings:
                            st.warning(warning)
                    else:
                        st.write("前置预警：无；证据迁移边不参与前置判断。")

                    can_activate, parallel_message = engine.check_parallel_limit(
                        st.session_state.active_nodes,
                        node_id,
                    )
                    st.write(f"并行限制检查：{parallel_message}")

                    evidence_ok, evidence_message = engine.check_evidence_gate(
                        node_id,
                        ai_status,
                    )
                    st.write(evidence_message)

                    vector_ok = False
                    vector_detail = "证据门禁未通过，未执行经验矢量门禁。"
                    if evidence_ok:
                        vector_ok, vector_detail = engine.can_unlock_by_vector(
                            node_id,
                            current_vector,
                            ai_status,
                        )

                    if not can_activate:
                        st.error(f"激活被拒绝：{parallel_message}")
                        gate_status.update(
                            label="并行限制拦截",
                            state="error",
                            expanded=False,
                        )
                    elif not evidence_ok:
                        st.error(evidence_message)
                        gate_status.update(
                            label="证据门禁拦截",
                            state="error",
                            expanded=False,
                        )
                    elif not vector_ok:
                        st.error(f"经验矢量门禁拒绝：{vector_detail}")
                        gate_status.update(
                            label="经验矢量门禁拦截",
                            state="error",
                            expanded=False,
                        )
                    else:
                        # 只有所有门禁通过后才写入真实会话状态。
                        st.session_state.active_nodes.append(node_id)
                        st.success(
                            f"节点 {node_id} 已解锁；当前激活节点："
                            + ", ".join(st.session_state.active_nodes)
                        )
                        gate_status.update(
                            label="通关成功",
                            state="complete",
                            expanded=False,
                        )
                        st.balloons()
