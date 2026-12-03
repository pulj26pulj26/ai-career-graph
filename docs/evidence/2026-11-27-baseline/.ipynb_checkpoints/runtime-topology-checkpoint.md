# Runtime Topology

## Control plane
- Tencent Cloud Lighthouse / Dify

## AutoDL A：代码与可靠性实验区
- AI Career Graph 仓库
- reliability-lab 分支
- baseline-rag 标签
- 后续 FastAPI、记忆服务、压测、监控与回滚验证

## AutoDL B：模型推理区
- Ollama
- Qwen2.5
- 后续可部署 vLLM／AWQ

## 当前模型访问方式
- [ ] SSH tunnel
- [ ] 内网直连

## Ollama Endpoint
- 待填写：http://127.0.0.1:11434（SSH隧道）或 http://<B内网IP>:11434

## 备注
- A服务器本地没有模型进程时，不代表B服务器模型未运行。
- 生产可靠性测试必须记录A→B的网络延迟与故障。
